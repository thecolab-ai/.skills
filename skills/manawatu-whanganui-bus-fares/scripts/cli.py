#!/usr/bin/env python3
"""Read the published Connect bus fare and cap tables for one zone count."""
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

URL = "https://www.goconnect.org.nz/fares/fare-information"
OWNER = "Horizons Regional Council"
TERMS = "© Horizons Regional Council. https://www.goconnect.org.nz/terms-and-conditions"
FARES = ["Adult Bee Card", "Child Bee Card", "Concession", "Community Connect",
         "Adult Cash", "Child Cash", "Under 5", "SuperGold*"]
TRIPS = "Trips Before Fare Cap"
ADULT_CAP = ["Base Fare", TRIPS, "Max Spend Each Week"]
NEW_CAP = [TRIPS, "Adult", "Community Connect", "Child (5-12)", "Youth (13-18)", "Concession"]
NOTE = ("Published tables only. Service exceptions may apply. The standalone adult cap is undated. "
        "No ticket eligibility, current fare or route zone count is confirmed.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError("Missing or repeated date or condition")
    return clean(values[0])


def column(table, zone, labels):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) != len(labels) + 1 or table.count("<tr") != len(rows):
        raise ValueError("Incomplete fare rows")
    values = {}
    for i, row in enumerate(rows):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if (len(cells) != 5 or row.count("<td") != 5 or "<th" in row
                or re.search(r'(?:col|row)span="(?!1")', row)):
            raise ValueError("Changed zone columns")
        if not i:
            if cells != ["", "1 Zone", "2 Zone", "3 Zone", "4 Zone"]:
                raise ValueError("Unexpected zone header")
            continue
        label = labels[i - 1]
        pattern = r"[1-9]\d*" if label == TRIPS else r"Free|\$\d+\.\d{2}"
        if cells[0] != label or not all(re.fullmatch(pattern, v) for v in cells[1:]):
            raise ValueError(f"Missing or changed {label} row")
        values[label] = cells[zone]
    return values


def parse(page, zone):
    if ("</html>" not in page or "\ufffd" in page or page.count("<table") != 4
            or re.search(r'rel="next"|[?&]page=|load more', page, re.I)):
        raise ValueError("Incomplete or changed Connect fare page")
    parts = re.split(r"<table\b[^>]*>(.*?)</table>", page, flags=re.S)
    before, first, change, second, caps, adult, increase, new_cap, _ = parts
    start = one(r"<h2>Bus Fares</h2>\s*<p></p>\s*<p>Fares effective as of ([^<]+)</p>\s*$", before)
    later = one(r"<h2>New fare prices \(effective from ([^<]+)\)</h2>\s*$", change)
    cap_date = one(r"<h3>Fare cap from ([^<]+)</h3>", increase)
    old = datetime.strptime(start, "%d %B %Y").date()
    new = datetime.strptime(later, "%d %b %Y").date()
    if old >= new or cap_date != later or not caps.rstrip().endswith("<h3>Adult Fare Cap</h3>"):
        raise ValueError("Conflicting cap or fare headings")
    rules = [one(r"^\s*<p>\*SuperGold ([^<]+)</p>", part) for part in (change, caps)]
    if not all("Bee Card" in rule and "cash" in rule for rule in rules):
        raise ValueError("Incomplete SuperGold conditions")
    cap_rule = one(r"<h2>Fare capping</h2>\s*<p>(.*?)</p>", caps)
    if "registered Bee Card" not in cap_rule or "Monday" not in cap_rule or "Sunday" not in cap_rule:
        raise ValueError("Unexpected fare cap conditions")
    rows = [
        dict(table="Bus Fares", effective_from=old.isoformat(), values=column(first, zone, FARES),
             supergold_note="SuperGold " + rules[0]),
        dict(table="New fare prices", effective_from=new.isoformat(), values=column(second, zone, FARES),
             supergold_note="SuperGold " + rules[1]),
        dict(table="Adult Fare Cap", effective_from=None, values=column(adult, zone, ADULT_CAP)),
        dict(table="Fare cap from " + later, effective_from=new.isoformat(), values=column(new_cap, zone, NEW_CAP)),
    ]
    meta = provenance(URL, OWNER, licence=TERMS, latest_data=new.isoformat())
    meta.update(total=len(rows), zones=zone, currency="NZD", timezone="Pacific/Auckland",
                paging_complete=True, cap_rule=cap_rule, warning=NOTE,
                date_basis="Latest stated effective date, which may be future. Page update date unknown.")
    return result_envelope(rows, meta)


def display(data):
    meta = data["meta"]
    print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
    print(f"{meta['zones']} zone(s) | NZD | Pacific/Auckland | {meta['total']} tables, full page")
    print(NOTE)
    for row in data["results"]:
        print(f"\n{row['table']} | Effective from {row['effective_from'] or 'unknown'}")
        for label, amount in row["values"].items():
            print(f"{label}: {amount}")
        if "supergold_note" in row:
            print(row["supergold_note"])
    print(meta["cap_rule"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--zones", type=int, choices=range(1, 5), required=True, help="published zone count")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.goconnect.org.nz"}, timeout=12, max_bytes=500_000)
        data = parse(page, args.zones)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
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
