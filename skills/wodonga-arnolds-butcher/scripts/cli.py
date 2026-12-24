#!/usr/bin/env python3
"""Read the weekly price tables at The Butcher at Arnold’s in Wodonga."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402

OWNER = "The Butcher at Arnold’s"
HOST = "thebutcheratarnolds.com.au"
URL = f"https://{HOST}/index.php/this-weeks-prices/"
RIGHTS = "© The Butcher at Arnold’s. No open licence identified."
SECTIONS = {"specials": ["Weekly specials"], "bulk": ["Bulk buys"],
            "cuts": ["Beef and Wagyu", "Pork", "Lamb and goat"]}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def dates(section, intro, today):
    if section != "specials":
        stamp, = re.findall(r"Week commencing (\d+ \w+ \d{4})", intro)
        start = datetime.strptime(stamp, "%d %B %Y").date()
        note = "End date unknown"
        if not 0 <= (today - start).days < 7:
            note = "Outside stated week. Current price unknown"
        return dict(week_commencing=start.isoformat(), note=note)

    pair, = re.findall(r"Weekly specials In-store: (.+?) Online: (.+)", intro)
    windows = {}
    for channel, label in zip(("in_store", "online"), pair):
        first, last = label.split(" to ")
        # A shared month or year is sometimes printed only on the last date.
        first = " ".join(first.split() + last.split()[len(first.split()):])
        start, end = [datetime.strptime(s, "%A %d %B %Y").date() for s in (first, last)]
        if (end < start or start.strftime("%A") != first.split()[0]
                or end.strftime("%A") != last.split()[0]):
            raise ValueError("Inconsistent special dates")
        windows[channel] = dict(start=start.isoformat(), end=end.isoformat(), published=label)
        if not start <= today <= end:
            windows[channel]["note"] = "Outside stated dates. Current price unknown"
    return windows


def table_rows(section, label, body):
    unit = "carton" if section == "bulk" else "kg"
    special = section == "specials"
    headers = ["Product", "Size / details", f"Price / {unit}"]
    if special:
        headers = ["Category", *headers[:2], "Price"]
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if (len(rows) < 2 or len(rows) != body.count("<tr")
            or [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != headers
            or body.count("<td") != len(headers) * (len(rows) - 1)):
        raise ValueError(f"Unexpected columns or incomplete table in {label}")
    for row in rows[1:]:
        cells = [text(x) for x in re.findall(r"<td>(.*?)</td>", row, re.S)]
        if len(cells) != len(headers) or not all(cells):
            raise ValueError(f"Invalid row in {label}")
        product, details, price = cells[-3:]
        amount = re.fullmatch(r"\$(\d+\.\d\d)" + (r" / kg" if special else ""), price)
        if not amount:
            raise ValueError(f"Unknown price basis in {label}")
        yield dict(section=section, group=cells[0] if special else label,
                   product=product, details=details, price_aud=amount[1], per=unit)


def parse(page, today):
    blocks = re.findall(r'<section id="(specials|bulk|cuts)">(.*?)</section>', page, re.S)
    if ('class="arnolds-prices"' not in page or "</html>" not in page or "\ufffd" in page
            or 'rel="next"' in page or page.count("<table") != sum(map(len, SECTIONS.values()))
            or [key for key, _ in blocks] != list(SECTIONS)):
        raise ValueError("Incomplete or changed weekly price page")
    periods, rows = {}, []
    for key, block in blocks:
        tables = re.findall(r'<table aria-label="([^"]+)">(.*?)</table>', block, re.S)
        if [name for name, _ in tables] != SECTIONS[key]:
            raise ValueError(f"Missing or changed table in {key}")
        periods[key] = dates(key, text(block.split("<table")[0]), today)
        for label, body in tables:
            rows.extend(table_rows(key, label, body))
    return periods, rows


def local_day():
    return datetime.now(ZoneInfo("Australia/Melbourne")).date()


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("match", nargs="?", help="Words in group, product or size")
    parser.add_argument("--section", choices=SECTIONS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        if args.match is not None and not plain(args.match):
            raise Invalid("Supply a nonempty search term")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=800_000)
        day = local_day()
        periods, rows = parse(page, day)
        words = plain(args.match).split()
        matches = []
        for row in rows:
            name = plain(" ".join(row[k] for k in ("group", "product", "details")))
            if (not args.section or args.section == row["section"]) and all(w in name for w in words):
                matches.append(row)
        if not matches:
            raise Invalid("No matching published price. Stock unknown.")
        meta.update(periods=periods, local_date=day.isoformat(), timezone="Australia/Melbourne",
                    total=len(rows), returned=len(matches), paging_complete=True,
                    note="Advertised prices only. Stock and final costs unknown.")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify price page: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, URL, m["retrieved_at"], RIGHTS)
        print(m["returned"], "of", m["total"], "published lines.", m["note"])
        print(m["local_date"], m["timezone"])
        current = None
        for row in data["results"]:
            if current != row["section"]:
                current = row["section"]
                period = m["periods"][current]
                print(current)
                if current == "specials":
                    for channel, window in period.items():
                        print(channel, window["published"], window.get("note", ""))
                else:
                    print("Week commencing", period["week_commencing"], period["note"])
            print(row["group"], row["product"], row["details"],
                  f"AUD {row['price_aud']} / {row['per']}", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
