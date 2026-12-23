#!/usr/bin/env python3
"""Read the Wellington Zoo visitor page without opening its booking service."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.wellingtonzoo.com/visit/plan-your-day"
OWNER = "Wellington Zoo"
WARNING = ("Source date unknown. Ordinary hours and talk times may change. "
           "No confirmation for a particular date, ticket eligibility or availability.")
GROUPS = {"entry": "General Entry", "membership": "Zoo Crew Annual Membership"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def one(pattern, page):
    hits = re.findall(pattern, page, re.S)
    if len(hits) != 1 or not hits[0].strip():
        raise ValueError("Missing or repeated visitor page section")
    return hits[0]


def prices(page, meta):
    sections = re.split(r'(General Entry|Zoo Crew Annual Membership)\s*</p>', page)
    if sections[1::2] != list(GROUPS.values()) or page.count("timeline__entry") != 14:
        raise ValueError("Price groups or table size changed")
    rows = []
    for group, body, expected in zip(GROUPS, sections[2::2], (9, 5)):
        pairs = re.findall(r'<div class="timeline__name">([^<]+)</div>\s*'
                           r'<div class="timeline__price[^"]*">([^<]+)</div>', body)
        if len(pairs) != expected or body.count("timeline__price") != expected:
            raise ValueError("Incomplete price rows")
        labels = set()
        for name, value in pairs:
            ticket, price = clean(name), clean(value)
            if not ticket or ticket in labels or not re.fullmatch(r"FREE|\$\d+(?:\.\d{2})?", price):
                raise ValueError("Missing, duplicate or unrecognised price")
            labels.add(ticket)
            rows.append(dict(group=group, category=GROUPS[group], ticket=ticket, price=price))
    note = clean(one(r'<h2>[^<]*Welcome to Te Nukuao Wellington Zoo</h2>\s*<p>(.*?)</p>', page))
    if "discounts" not in note or "Caregivers" not in note:
        raise ValueError("Cannot verify entry conditions")
    meta.update(currency="NZD", visitor_note=note)
    return rows


def talks(page):
    block = one(r'Talk Times(?:&nbsp;|\s)*</strong></h4>(.*?)<script', page)
    lines = re.findall(r'<(?:h5|p)\b[^>]*>(.*?)</(?:h5|p)>', block, re.S)
    if " ".join(filter(None, map(clean, lines))) != clean(block):
        raise ValueError("Unrecognised talk schedule content")
    rows = []
    period = None
    for line in map(clean, lines):
        if not line:
            continue
        if line == "MORNING" and period is None:
            period = "AM"
            continue
        if line == "AFTERNOON" and period == "AM" and rows:
            period = "PM"
            continue
        match = re.fullmatch(r'((?:1[0-2]|[1-9]):[0-5]\d(AM|PM)) (.+)', line)
        if not match or match[2] != period:
            raise ValueError("Unexpected talk time or period")
        clock = datetime.strptime(match[1], "%I:%M%p").strftime("%H:%M")
        if rows and rows[-1]["time_local"] >= clock:
            raise ValueError("Talk entries repeated or out of order")
        rows.append(dict(time_local=clock, listed_time=match[1], talk=match[3]))
    if not rows or not rows[-1]["listed_time"].endswith("PM"):
        raise ValueError("Incomplete talk schedule")
    return rows


def parse(page, command, group=None):
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel="next"|[?&]page=|load more', page, re.I):
        raise ValueError("Incomplete, corrupt or paginated visitor page")
    hours = one(r"BannerSubtext:\s*'([^']+)'", page)
    if not re.fullmatch(r"(?:1[0-2]|[1-9])(?::[0-5]\d)?am - (?:1[0-2]|[1-9])(?::[0-5]\d)?pm", hours):
        raise ValueError("Unrecognised opening hours")
    meta = provenance(URL, OWNER)
    meta.update(source_date=None, warning=WARNING, ordinary_hours=hours, timezone="Pacific/Auckland")
    rows = prices(page, meta) if command == "prices" else talks(page)
    meta.update(total=len(rows), paging_complete=True)
    if group:
        rows = [r for r in rows if r["group"] == group]
    meta["returned"] = len(rows)
    return result_envelope(rows, meta)


def display(data):
    meta = data["meta"]
    print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
    print(f"Ordinary hours {meta['ordinary_hours']} Pacific/Auckland | {WARNING}")
    print(f"{meta['returned']}/{meta['total']} entries, all pages read")
    for row in data["results"]:
        if "ticket" in row:
            print(f"{row['category']} | {row['ticket']} | {row['price']} (NZD)")
        else:
            print(row["listed_time"], row["talk"])
    if "visitor_note" in meta:
        print(meta["visitor_note"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prices = commands.add_parser("prices", help="visitor prices in NZD")
    prices.add_argument("--group", choices=list(GROUPS))
    for child in (prices, commands.add_parser("talks", help="published animal talk times")):
        child.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.wellingtonzoo.com"}, timeout=10, max_bytes=500_000)
        data = parse(page, args.command, getattr(args, "group", None))
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
