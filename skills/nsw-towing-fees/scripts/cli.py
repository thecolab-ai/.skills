#!/usr/bin/env python3
"""Read NSW Fair Trading's light or heavy vehicle maximum tow charges."""
import argparse
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = ("https://www.nsw.gov.au/legal-and-justice/consumer-rights-and-protection/services/"
        "your-rights-when-your-vehicle-towed/tow-truck-fees-for-")
PAGES = {kind: BASE + kind + "-vehicles" for kind in ("light", "heavy")}
OWNER = "NSW Fair Trading"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
FIRST = "Maximum charge for the first hour"
LAYOUT = {
    "light": {
        "Towing fees": ["Item", "Maximum charge"],
        "Fees for salvage from an area other than a road or road related area": ["Item", "Maximum charge"],
        "Fees for storage within an authorised holding yard": [
            "Vehicle and location", "Maximum charge for each 24 hours or part of 24 hours"],
    },
    "heavy": {
        "Fees based on tow truck class": ["Equipment and service", FIRST, FIRST + " – stolen vehicle",
                                          "Maximum charge per hour thereafter", "Notes"],
        "Site attendance and administration fees": ["Equipment and service", "Maximum charge", "Notes"],
        "Stand by rates": ["Equipment and service", FIRST,
                           "Maximum charge per hour or part of hour after the first hour"],
    },
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def record(row, section, headings):
    values = [clean(s) for s in re.findall(r"<td>(.*?)</td>", row, re.S)]
    if len(values) != len(headings) or len(values) != row.count("<td") or not all(values):
        raise ValueError("missing or changed cells")
    note = values.pop() if headings[-1] == "Notes" else None
    item, *amounts = values
    for amount in amounts:
        if not re.fullmatch(r"\$\d+(?:\.\d{2})?(?: per km| for each hour or part of an hour)?|\d+%", amount):
            raise ValueError("unrecognised amount or unit")
    return dict(section=section, item=item, charges=dict(zip(headings[1:], amounts)), notes=note)


def parse(page, kind, today):
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(r"""rel=['"]next""", page, re.I)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [PAGES[kind]]):
        raise ValueError("incomplete, paged or unexpected fee page")
    stamp, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    blocks = re.split(r"(<table\b.*?</table>)", main, flags=re.S)
    if main.count("<table") != len(LAYOUT[kind]) or len(blocks) != 2 * len(LAYOUT[kind]) + 1:
        raise ValueError("missing or unexpected table")
    intro = clean(blocks[0])
    start = "Find the maximum charges" if kind == "light" else "Summary of maximum tow fees"
    conditions = intro[intro.index(start):intro.index("On this page")].strip()
    period, = re.findall(r"valid for the (\d{4} to \d{4}) period", conditions)
    year = today.year if today.month >= 7 else today.year - 1
    if period != f"{year} to {year+1}" or date.fromisoformat(stamp) > today:
        raise ValueError("expired or future fee period")
    if "exclude any applicable GST" not in conditions or "quick reference guide only" not in conditions:
        raise ValueError("unverified GST or scope")
    hours, = re.findall(r"Business hours are defined as [^.]+\.", clean(main))
    results, skipped = [], []
    for (section, expected), before, table in zip(LAYOUT[kind].items(), blocks[:-1:2], blocks[1::2], strict=True):
        title, = re.findall(r"<h2>(.*?)</h2>", before, re.S)
        headers = [clean(c) for c in re.findall(r"<th>(.*?)</th>", table, re.S)]
        if clean(title) != section or headers != expected:
            raise ValueError("changed table or fee column order")
        body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
        if not rows or len(rows) != table.count("<tr") - 1 or len(rows) != body.count("</tr>"):
            raise ValueError("incomplete fee rows")
        for position, row in enumerate(rows, 1):
            try:
                results.append(record(row, section, headers))
            except ValueError as exc:
                skipped.append(f"{section} row {position} ({clean(row)[:90]}): {exc}")
    if not results:
        raise ValueError("no readable charges")
    return results, dict(latest_data=stamp, fee_period=period, conditions=conditions, business_hours=hours,
                         skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("vehicle", choices=PAGES)
    parser.add_argument("--match", help="substring of section or item")
    parser.add_argument("--json", action="store_true")
    url = PAGES["light"]
    try:
        args = parser.parse_args(argv)
        url = PAGES[args.vehicle]
        term = (args.match or "").strip().casefold()
        if args.match is not None and not term:
            raise Invalid("Enter an item or section")
        page = nzfetch.fetch_text(url, allowed_hosts={"www.nsw.gov.au"}, timeout=15, max_bytes=500000)
        results, details = parse(page, args.vehicle, datetime.now(ZoneInfo("Australia/Sydney")).date())
        rows = [r for r in results if term in r["item"].casefold() or term in r["section"].casefold()]
        meta = provenance(url, OWNER, licence=CREDIT)
        meta.update(**details, currency="AUD", timezone="Australia/Sydney", vehicle=args.vehicle,
                    returned=len(rows), total=len(results) + details["skipped_count"], paging_complete=True)
        if not rows:
            return error_envelope(2, "No verified match. Fee unknown.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify tow fees: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if m.get("partial"):
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(OWNER, m["source_url"], CREDIT)
            print("{vehicle} | {fee_period} | AUD | NSW local time | updated {latest_data} | retrieved {retrieved_at}".format(**m))
            print("{returned}/{total} items".format(**m), m["conditions"], m["business_hours"])
            for row in data["results"]:
                print(row["section"], row["item"], sep=" | ")
                for column, amount in row["charges"].items():
                    print(" ", column, amount)
                if row["notes"]:
                    print(" ", row["notes"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
