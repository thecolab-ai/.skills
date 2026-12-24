#!/usr/bin/env python3
"""Canonical Python CLI for bay-of-plenty-bus-fares."""
from __future__ import annotations

import html
import unicodedata
import argparse
import json
import re
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

BASE = "https://www.baybus.co.nz/fares-and-bee-card/fares/"
REGIONS = {"tauranga": "tauranga-and-western-bay", "rotorua": "rotorua", "eastern": "eastern-bay"}
PUBLISHER = "Bay of Plenty Regional Council Toi Moana"
LICENCE = "© Bay of Plenty Regional Council Toi Moana. Personal, informational and non-commercial use only."
PASSENGERS = {
    "adult": {"Adult"},
    "youth": {"Child/Youth (5-18)", "Child/Youth - 5-18 years"},
    "community": {"Community Connect"},
    "tertiary-senior": {"Tertiary, Senior", "Senior, Tertiary"},
    "supergold": {"SuperGold"},
}
# Service titles, expected number of tables, and square matrix sizes where applicable.
SERVICES = {
    "tauranga": [
        ("Tauranga urban and school bus fares", 8, None),
        ("Te Puke fares", 8, None),
        ("Katikati and Ōmokoroa fares", 8, 4),
        ("Waihī Beach Town Connector fares", 4, None),
    ],
    "rotorua": [
        ("Rotorua urban fares", 8, None),
        ("Murupara - Rotorua fares", 8, 5),
        ("Ruatāhuna via Murupara", 3, 6),
    ],
    "eastern": [
        ("Whakatāne - Ōpōtiki fares", 8, 5),
        ("Whakatāne - Ōhope fares", 8, None),
        ("Matatā - Whakatāne fares", 3, 3),
        ("Kawerau - Whakatāne fares", 8, 4),
        ("Whakatāne - Tauranga fares", 8, 6),
        ("Pōtaka - Ōpōtiki fares", 4, 5),
    ],
}
PRICE = r"\$ ?\d+(?:\.\d{2})?|Free|N/A|[-–]"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete fare {tag}")
    return parts


def normalized(value):
    return plain(value)


def table_rows(table, service, category, method):
    title, _, size = service
    rows = []
    if re.search(r"rowspan|<th\b", table):
        raise ValueError("Unexpected merged rows or heading cells")
    for tr in elements("tr", table):
        row = [text(c) for c in elements("td", tr)]
        if "colspan" in tr:
            if (tr.count('colspan="2"') != 1 or len(row) != 2 or "Daysaver" not in row[0]
                    or category != "youth" or method != "Bee Card" or size):
                raise ValueError("Unrecognised merged rate")
            row.append(row[-1])
        rows.append(row)
    if size:
        width = height = size
        headers = 2 if title.startswith("Pōtaka") else 1
        labels = headers
    else:
        labels = 1
        headers = int(method.startswith("Bee Card") and category in {"youth", "supergold"})
        width = (4 if category == "supergold" else 3) if headers else 2
        height = 1 + headers
        if title.startswith("Te Puke") or ("urban" in title and
                (method == "Cash" or category in {"adult", "youth"})):
            height += 1
    if len(rows) != height or any(len(row) != width for row in rows):
        raise ValueError(f"Changed table size for {title} {category} {method}")
    for row in rows[:headers]:
        if any(row[:labels]) or not all(row[labels:]):
            raise ValueError("Missing or shifted heading")
    for row in rows[headers:]:
        if not all(row[:labels]) or any(not re.fullmatch(PRICE, x, re.I) for x in row[labels:]):
            raise ValueError("Missing or unrecognised fare")
    return rows


def panel(body, service, category):
    title, count, _ = service
    methods = ["Bee Card", "Cash"]
    if count < 8:
        methods = [] if category == "supergold" else ["Cash"]
    elif category in ("community", "supergold"):
        methods = ["Bee Card"]
    chunks = re.split(r"<table\b[^>]*>(.*?)</table>", body, flags=re.S)
    if len(chunks) != 2 * len(methods) + 1 or body.count("<table") != len(methods):
        raise ValueError(f"Missing payment table for {title}")
    tables = []
    for i, method in enumerate(methods):
        before, table = chunks[2*i:2*i + 2]
        heading = [text(h) for h in re.findall(r"<h[456][^>]*>(.*?)</h[456]>", before, re.S)]
        if not heading or heading[-1] not in {method, method + " - before 9am"}:
            raise ValueError("Missing or changed payment method")
        tables.append(dict(heading=heading[-1], context=text(before),
                           rows=table_rows(table, service, category, method)))
    trailing = text(chunks[-1])
    if not tables and "free" not in trailing.lower():
        raise ValueError("Missing SuperGold condition")
    if category == "supergold" and not title.startswith("Pōtaka") and "after 9am" not in text(body):
        raise ValueError("Missing SuperGold hours")
    if category == "youth" and count == 8 and not service[2] and "school term" not in text(body):
        raise ValueError("Missing school term condition")
    if category == "youth" and title.startswith("Tauranga") and "except routes 80 and 81" not in text(body):
        raise ValueError("Missing route exception")
    return tables, trailing or None


def parse(page, args):
    if "</html>" not in page or re.search(r'pagination|\ufffd', page):
        raise ValueError("Incomplete or paginated Baybus page")
    empty_page.no_next_page(page)
    sections = elements("section", page)
    if sum(s.count("<table") for s in sections) != page.count("<table"):
        raise ValueError("Unrecognised tables outside fare sections")
    notices, excluded, records = [], [], []
    expected = SERVICES[args.region]
    seen = []
    for section in sections:
        if "<accordion-item" not in section:
            if "<table" in section:
                notices.append(text(section))
            continue
        intro = text(section.partition("<accordion-item")[0])
        title, = [text(t) for t in elements("h3", section)]
        if "From 20 July" in text(section) and "Current" in text(section):
            excluded.append(title)
            continue
        service, = [s for s in expected if s[0] == title]
        seen.append(title)
        categories = [k for k in PASSENGERS if k != "community" or service[1] != 3]
        items = re.findall(r'<accordion-item\b[^>]+title="([^"]+)"[^>]*>(.*?)</accordion-item>', section, re.S)
        if (len(items) != len(categories) or len(items) != section.count("<accordion-item")
                or section.count("<table") != service[1]):
            raise ValueError(f"Changed fare categories for {title}")
        for (label, body), category in zip(items, categories):
            if text(label) not in PASSENGERS[category]:
                raise ValueError("Changed passenger heading")
            tables, trailing = panel(body, service, category)
            records.append(dict(service=title, service_context=intro, passenger=text(label), category=category,
                                tables=tables, trailing_note=trailing))
    if seen != [s[0] for s in expected] or any(t not in seen for t in excluded):
        raise ValueError("Missing, repeated or changed service headings")
    if len(notices) != 1 or "For now, keep paying" not in notices[0] or "2027" not in notices[0]:
        raise ValueError("Payment transition notice changed. Check fare validity")
    rows = [r for r in records if (not args.passenger or r["category"] == args.passenger)
            and (not args.service or normalized(args.service) in normalized(r["service"]))]
    if not rows:
        raise InputError("No matching service and passenger panel. Fare unknown")
    return rows, len(records), excluded, notices[0]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("region", choices=REGIONS)
    parser.add_argument("--service", help="substring of a service heading")
    parser.add_argument("--passenger", choices=PASSENGERS)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.service is not None and not normalized(args.service):
            raise InputError("Missing service name")
        url = BASE + REGIONS[args.region] + "-fares"
        page = nzfetch.fetch_text(url, allowed_hosts={"www.baybus.co.nz"}, timeout=12, same_page=True)
        rows, total, excluded, notice = parse(page, args)
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        meta.update(total=total, returned=len(rows), paging_complete=True, partial=True,
                    excluded_comparisons=excluded, notice=notice, currency="NZD",
                    effective_date=None, time_zone="Pacific/Auckland",
                    note="Single-price panels only. Effective dates and validity unknown. "
                         "Current / From 20 July comparisons excluded. Dashes and missing fares are unknown.")
        data = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({url})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(LICENCE, f"NZD | Pacific/Auckland | {len(rows)} of {total} panels", notice, meta["note"], sep="\n")
        for r in rows:
            print(r["service_context"], "|", r["passenger"])
            for table in r["tables"]:
                print(table["context"])
                for row in table["rows"]:
                    print(" | ".join(row))
            if r["trailing_note"]:
                print(r["trailing_note"])
        print(f"{url} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
