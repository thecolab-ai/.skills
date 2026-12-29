#!/usr/bin/env python3
"""Read current published goBay fare tables and conditions."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Hawke's Bay Regional Council"
SOURCE = "https://www.gobay.co.nz/information/tickets-and-fares"
CREDIT = "© Hawke's Bay Regional Council and respective providers"
NOTICE = ("Standard published fares. Check page banners for exceptions. Age bands overlap at 5 and 18. "
          "The free child text says under 5. Eligibility and actual charges unknown.")
CATEGORIES = {"adult 18+", "youth 5 18 years", "child 0 5 years", "supergold peak", "community services card"}


def age_warning(days):
    return " This schedule is over 366 days old. Check for updates." if days > 366 else ""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def passenger_key(value, *, keep_brackets=False):
    words = plain(value)
    if not keep_brackets:
        words = " ".join(words.replace("(", " ").replace(")", " ").split())
    return re.sub(r"\bsuper gold\b", "supergold", words)


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split()).replace(" .", ".")


def alerts(page):
    area, = re.findall(r'</header>(.*?)<button id="uparrow"', page, re.S)
    blocks = re.findall(r'<div id="site-message-\d+"[^>]*data-lastedited="([^"]+)"[^>]*>(.*?)<button', area, re.S)
    if len(blocks) != area.count('role="alert"') or len(blocks) != area.count('id="site-message-'):
        raise ValueError("Changed alert markup")
    messages = [dict(edited=stamp, text=text(body)) for stamp, body in blocks]
    if (any(not m["text"] for m in messages)
            or text(area).replace("×", "").split() != " ".join(m["text"] for m in messages).split()):
        raise ValueError("Incomplete site banner")
    return messages


def fares(table, zone, skipped):
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (len(records) != table.count("</tr>") or len(records) != len(re.findall(r"<tr\b", table))
            or re.search(r"rowspan", table) or not records):
        raise ValueError("Incomplete fare rows")
    cells = [[text(s) for s in re.findall(r"<td\b[^>]*>(.*?)</td>", record, re.S)] for record in records]

    def intact(pos):
        record = records[pos]
        return (len(cells[pos]) == record.count("<td") == record.count("</td>") == 3
                and "colspan" not in record and not re.search(r"<(?:del|s|strike)\b", record, re.I)
                and " ".join(cells[pos]) == text(record))

    if not intact(0) or cells[0] != ["Passenger type", "Cash", "Bee Card"]:
        raise ValueError("Changed fare header")
    labels = Counter(passenger_key(row[0]) for row in cells[1:] if row)
    missing = CATEGORIES.difference(labels)
    if len(cells) - 1 < len(CATEGORIES) or len(missing) > 1:
        raise ValueError("Missing or changed passenger categories")
    result = []
    for pos, row in enumerate(cells[1:], 1):
        passenger = row[0] if row else ""
        key = passenger_key(passenger)
        if (not intact(pos) or not key or "\ufffd" in passenger or labels[key] != 1
                or (missing and key not in CATEGORIES)
                or not all(re.fullmatch(r"Free|\$[0-9]+\.[0-9]{2}", price) for price in row[1:])):
            skipped.append(f"Zone {zone} row {pos}: {passenger or 'unknown passenger'}")
            continue
        _, cash, bee = row
        result.append(dict(zones=zone, passenger=passenger, cash=cash, bee_card=bee))
    if not result:
        raise ValueError(f"No verifiable fares for zone {zone}")
    return result, missing


def parse(page, today):
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated page")
    parts = re.findall(r'<h2 class="accordion-header"[^>]*>(.*?)</h2>\s*<div[^>]*>\s*'
                       r'<div class="accordion-body">(.*?)</div>', page, re.S)
    sections = {text(name): body for name, body in parts}
    if len(sections) != len(parts) or len(parts) != page.count('class="accordion-body"'):
        raise ValueError("Changed fare panels")
    heading, = [name for name in sections if name.startswith("Fares from ")]
    stamp = datetime.strptime(heading, "Fares from %A %B %d %Y").date()
    if stamp.strftime("%A") != heading.split()[2] or stamp > today:
        raise ValueError("Future, inconsistent or stale fare date")
    active = sections.pop(heading)
    zones = text(sections.pop("Zones and transfers", ""))
    offpeak = text(sections.pop("Off Peak Times", ""))
    tagging = text(sections.pop("Don't forget to tag off!", ""))
    if (any(not name.startswith("Fares until ") for name in sections)
            or not all(s in zones for s in ("One Zone Trips:", "Two Zone Trips:", "EIT or Clive", "same zone",
                                            "90 minutes", "return trips or SuperGold", "paying by cash"))
            or not all(s in offpeak for s in ("Weekdays", "weekends", "public holidays", "SuperGold", "9am", "3pm"))
            or "default fare of two zones" not in tagging):
        raise ValueError("Missing fare restrictions or new panel")
    before, one, first, between, two, second, after = re.split(
        r"<h3>(.*?)</h3>\s*<table\b[^>]*>(.*?)</table>", active, flags=re.S)
    if (text(one) != "One-zone fare" or text(two) != "Two zone fare" or text(between)
            or active.count("<table") != 2 or "Children under 5 travel free" not in text(before)
            or "Clive or EIT are one-zone trips" not in text(after)):
        raise ValueError("Changed fare bands or conditions")
    if "\ufffd" in page.replace(first, "").replace(second, ""):
        raise ValueError("Damaged fare conditions")
    skipped = []
    one_zone, missing_one = fares(first, 1, skipped)
    two_zone, missing_two = fares(second, 2, skipped)
    if missing_one & missing_two:
        raise ValueError("Passenger category missing from both tables")
    rules = [text(before), text(after), zones, offpeak, tagging]
    return one_zone + two_zone, stamp.isoformat(), rules, alerts(page), skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--zones", choices=("1", "2"))
    parser.add_argument("--passenger", help="substring of the passenger type")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        # A partial bracket narrows a substring, e.g. "(5" excludes "0-5".
        literal = plain(args.passenger)
        keep_brackets = literal.count("(") != literal.count(")")
        term = passenger_key(args.passenger, keep_brackets=keep_brackets)
        if args.passenger is not None and not term:
            raise Invalid("Supply text or omit --passenger")
        raw, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={"www.gobay.co.nz"}, timeout=15, max_bytes=500000)
        if final.rstrip("/") != SOURCE:
            raise ValueError("Redirect changed the fare page")
        rows, date, rules, banners, skipped = parse(raw.decode("utf-8", "replace"), nztime.now().date())
        matches = [r for r in rows if term in passenger_key(r["passenger"], keep_brackets=keep_brackets) and
                   (not args.zones or str(r["zones"]) == args.zones)]
        if not matches and skipped:
            raise ValueError("Cannot verify a match with skipped fares: " + ", ".join(skipped))
        if not matches:
            raise Invalid("No matching published passenger label")
        meta = provenance(SOURCE, OWNER, licence=CREDIT, latest_data=date)
        meta.update(total=len(rows), returned=len(matches), paging_complete=True, currency="NZD",
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    timezone="Pacific/Auckland", notice=NOTICE + age_warning((nztime.now().date() - datetime.fromisoformat(date).date()).days), banners=banners, conditions=rules)
        return result_envelope(matches, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(SOURCE, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, m["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT, SOURCE, "retrieved", m["retrieved_at"])
        print("{returned} of {total} rows | NZD from {latest_data} Pacific/Auckland | one page".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        for banner in m["banners"]:
            print("Site banner edited", banner["edited"], "(offset unknown)", banner["text"])
        for row in data["results"]:
            print("{zones} zone | {passenger} | Cash {cash} | Bee Card {bee_card}".format(**row))
        print(*m["conditions"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
