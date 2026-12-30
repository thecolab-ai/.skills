#!/usr/bin/env python3
"""Read NSW Electoral Commission pay tables for the 2027 state election."""
import argparse
import html
import unicodedata
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "elections.nsw.gov.au"
URL = "https://" + HOST + "/about-us/work-with-us"
PAGE = URL + "/state-election-work-opportunities/rate-of-pay-and-allowances-2027-nsw-state-election"
OWNER = "NSW Electoral Commission"
LICENCE = ("© State of New South Wales through the NSW Electoral Commission. "
           "CC BY 4.0 with exceptions. Selected and reformatted. https://creativecommons.org/licenses/by/4.0/")
GROUPS = {"early": "Early voting centre positions", "office": "Election Manager's Office positions",
          "day": "Election day positions"}
HOURLY = ["Role", "Hourly rate – Monday to Friday", "Hourly rate – Saturday", "Hourly rate – Sunday"]
PACKAGE = ["Election day role", "*Total Election Day fee (excl. super, phone and mileage)"]
TITLE = "Rates of pay and allowances – State elections"
NOTE = "2027 NSW State election only. Amounts assumed AUD. No individual earnings or current vacancy information."
CASH = re.compile(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}")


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


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def clean(value):
    return " ".join(html.unescape(value).split())


def cells(row, tag):
    pattern = re.compile(fr'<{tag}(?: style="width: [0-9.]+%")?>(.*?)</{tag}>', re.S)
    if pattern.sub("", row).strip():
        raise ValueError("Unrecognised cells or withdrawal")
    values = []
    for value in pattern.findall(row):
        text = clean(re.sub(r"</?p>|<br>", " ", value))
        if not text or any(c in text for c in "<>\ufffd"):
            raise ValueError("Unreadable cell")
        values.append(text)
    return values


def role_label(text):
    return text if any(c.isalpha() for c in plain(text)) else None


def read_table(section, body):
    title = GROUPS[section]
    head = PACKAGE if section == "day" else HOURLY
    match = re.fullmatch(r'<table class="table cke_show_border" summary="[^"]+"><thead>\s*'
                         r'<tr>(.*?)</tr>\s*</thead>\s*<tbody>(.*?)</tbody></table>(.*)', body.strip(), re.S)
    if not match or cells(match[1], "th") != head:
        raise ValueError("Unverified table or pay units")
    tail = match[3].strip()
    condition = None
    if section == "day":
        note = re.fullmatch(r"<p>\*([^<]+)</p>", tail)
        if not note or "\ufffd" in clean(note[1]) or not all(
                word in clean(note[1]) for word in ("meal allowance", "training fee", "successful completion",
                                                    "election day duties")):
            raise ValueError("Unverified package conditions")
        condition = clean(note[1])
    elif re.sub(r"<p>\s*<br>\s*</p>", "", tail).strip():
        raise ValueError("Unexpected qualification after rates")
    parts = re.findall(r"<tr\b[^>]*>.*?</tr>", match[2], re.S)
    if not parts or re.sub(r"<tr\b[^>]*>.*?</tr>", "", match[2], flags=re.S).strip():
        raise ValueError("Incomplete pay rows")
    parsed, skipped = [], []
    for pos, part in enumerate(parts, 1):
        try:
            if not part.startswith("<tr>"):
                raise ValueError("Altered or withdrawn row")
            values = cells(part[4:-5], "td")
            if not values or not role_label(values[0]):
                raise ValueError("Missing or unreadable role title")
            if len(values) != len(head) or not all(CASH.fullmatch(v) for v in values[1:]):
                raise ValueError("Unverified pay amount or column count")
            parsed.append((pos, dict(section=title, role=values[0], rates=dict(zip(head[1:], values[1:])),
                                     package_conditions=condition)))
        except ValueError as exc:
            first = re.search(r"<td\b[^>]*>(.*?)</td>", part, re.S)
            label = clean(re.sub("<[^>]+>", " ", first[1])) if first else None
            skipped.append(dict(section=title, row=pos, role=role_label(label), reason=str(exc)))
    counts = Counter(plain(r["role"]) for _, r in parsed)
    rows = []
    for pos, r in parsed:
        if counts[plain(r["role"])] != 1:
            skipped.append(dict(section=title, row=pos, role=r["role"], reason="Repeated role"))
        else:
            rows.append(r)
    return rows, skipped


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (f"<h1>{TITLE}</h1>" not in page or '<h3 id="isPasted">2027 NSW State election</h3>' not in page
            or "</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'>/])""", page, re.I)):
        raise ValueError("Wrong election or incomplete page")
    stamp, = re.findall(r"<p>Last updated ([^<]+)</p>", page)
    updated = datetime.strptime(stamp, "%d %B %Y at %I:%M %p").date()
    if updated.year not in (2026, 2027) or updated > today:
        raise ValueError("Unexpected page update date")
    article = page.split(f"<h1>{TITLE}</h1>")[1].split("</article>")[0]
    sections = re.split(r'<h2(?: id="isPasted")?>([^<]+)</h2>', article)
    headings = [clean(s) for s in sections[1::2]]
    if set(headings) - set(GROUPS.values()) or article.count("<table") != len(headings):
        raise ValueError("Changed pay sections")
    rows, skipped = [], []
    for key, title in GROUPS.items():
        try:
            if headings.count(title) != 1:
                raise ValueError("Missing or repeated table")
            body = sections[2 + 2 * headings.index(title)]
            found, missing = read_table(key, re.sub(r"(?:\s*</div>|\s*</section>)+\s*$", "", body))
            rows.extend(found)
            skipped.extend(missing)
        except ValueError as exc:
            skipped.append(dict(section=title, row=None, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable pay rows")
    return stamp, updated.isoformat(), rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", nargs="?", choices=GROUPS, type=plain)
    parser.add_argument("--role", help="Find a whole word or phrase in a role title, e.g. Manager 2-3")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.role)
        if args.role is not None and not term:
            raise Invalid("Supply a role title or omit --role")
        page = read_page(PAGE, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
        stamp, date, rows, skipped = parse(page, today or datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.section or r["section"] == GROUPS[args.section]]
        if term:
            # Keep level 1 distinct from 10-11 and 12+.
            phrase = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)")
            selected = [r for r in selected if phrase.search(plain(r["role"]))]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=date)
        total = None if any(x["row"] is None for x in skipped) else len(rows) + len(skipped)
        meta.update(page_updated=stamp, note=NOTE, total=total, returned=len(selected), partial=bool(skipped),
                    skipped=skipped, skipped_count=len(skipped), paging_complete=True)
        if not selected:
            if term:
                if skipped:
                    return error_envelope(6, "Cannot verify the role search on incomplete pay tables", meta)
                return error_envelope(2, "No matching role in the selected pay tables", meta)
            return error_envelope(6, "Requested pay section unavailable", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify rates: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, URL, "updated", m["page_updated"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"] or "unknown", "roles.", NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for row in data["results"]:
            print(row["section"], "|", row["role"])
            for label, amount in row["rates"].items():
                print(" ", label, amount)
        if data["results"][-1]["package_conditions"]:
            print("*", data["results"][-1]["package_conditions"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
