#!/usr/bin/env python3
"""Read ATO super guarantee rates or general contributions caps for an income year."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
PAGES = {"guarantee": "super-guarantee", "caps": "contributions-caps"}
DOLLARS = r"\$[1-9]\d{0,2}(?:,\d{3})*"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def select(tables, caption, header, period):
    table, = [t for t in tables if f"<caption>{caption}</caption>" in html.unescape(t).replace("\xa0", " ")]
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != table.count("<tr"):
        raise ValueError(f"Incomplete table: {caption}")
    if [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != header:
        raise ValueError(f"Changed headers: {caption}")
    matches = []
    for row in rows[1:]:
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if not cells:
            raise ValueError("Missing data cells")
        if cells[0] == period:
            if len(cells) != len(header) or row.count("<t") != len(header):
                raise ValueError(f"Changed columns: {caption}")
            matches.append(cells[1:])
    if not matches:
        raise InputError(f"No exact row for {period} in {caption}")
    result, = matches
    return result


def guarantee(tables, year, page):
    start = int(year[:4])
    annual = start >= 2026
    if ("From 1 July 2026 the minimum super guarantee is calculated as a percentage of each eligible "
            "employee's qualifying earnings" not in page or "For quarters ending on or before 30 June 2026" not in page
            or "ordinary time earnings" not in page):
        raise ValueError("Changed earnings basis")
    if annual:
        base, = select(tables, "Table 23: Maximum contribution base from 1 July 2026",
                       ["Income year", "Maximum contribution base (annual)"], year)
        extra = {}
    else:
        base, payment = select(tables, "Table 24: Maximum contribution base up to 30 June 2026",
                               ["Income year", "Maximum contribution base (maximum income per quarter for super guarantee purposes)",
                                "Maximum super guarantee payment amount per quarter"], year)
        if not re.fullmatch(DOLLARS + r"\.[0-9]{2}", payment):
            raise ValueError("Invalid quarterly amount")
        extra = dict(maximum_sg_payment_aud_per_quarter=payment)
    period = f"1 July {start} – 30 June {start + 1}"
    if annual and f"1 July {start} onwards" in page:
        period = f"1 July {start} onwards"
    general, island = select(tables, "Table 21: Super guarantee percentage",
                             ["Period", "General super guarantee (%)",
                              "Super guarantee (%) for Norfolk Island (transitional rate) (from 1 July 2016)"], period)
    if not all(re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]+)?", v) for v in (general, island)):
        raise ValueError("Invalid super guarantee percentage")
    if not re.fullmatch(DOLLARS, base):
        raise ValueError("Invalid maximum contribution base")
    return dict(income_year=year, percentage_period=period, general_percent=general, norfolk_island_percent=island,
                earnings_basis="qualifying earnings" if annual else "ordinary time earnings",
                maximum_contribution_base_aud=base, base_period="year" if annual else "quarter", **extra)


def caps(tables, year, page):
    ref, age, concessional = select(tables, "Table 1.1: Concessional contributions caps",
                                    ["Income year", "Date", "Your age at this date", "Your concessional contribution cap"], year)
    other, = select(tables, "Table 4: Non-concessional contributions cap", ["Income year", "Amount of cap"], year)
    match = re.fullmatch(rf"({DOLLARS}),? see Note 1", other)
    if ref != "n/a" or age != "All ages" or not re.fullmatch(DOLLARS, concessional) or not match:
        raise ValueError("Changed cap, age group or footnote")
    note = ("From 1 July 2017, your non-concessional cap is nil for a financial year if, at the end of the "
            "previous financial year, you have a total superannuation balance greater than or equal to "
            "the general transfer balance cap.")
    if note not in page:
        raise ValueError("Cannot verify nil cap condition")
    return dict(income_year=year, general_concessional_cap_aud=concessional,
                general_non_concessional_cap_aud=match[1], balance_condition=note,
                scope="General annual caps only. Personal limits can differ with carry-forward or bring-forward rules.")


def parse_page(page, command, year, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if updated > today or not tables or len(tables) != page.count("<table") or 'rel="next"' in page:
        raise ValueError("Future page date or incomplete tables")
    reader = guarantee if command == "guarantee" else caps
    return [reader(tables, year, clean(page))], dict(latest_data=updated.isoformat(), total=1, complete=True)


def lookup(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("command", choices=PAGES)
    parser.add_argument("year", help="YYYY-YY income year")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    url = BASE + PAGES["guarantee"]
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.command]
        year = args.year.replace("-", "–")
        if not re.fullmatch(r"20[0-9]{2}–[0-9]{2}", year) or (int(year[:4]) + 1) % 100 != int(year[-2:]):
            raise InputError("Supply the income year as YYYY-YY")
        first = 2021 if args.command == "guarantee" else 2017
        if int(year[:4]) < first:
            raise InputError(f"{args.command} requires an income year starting in {first} or later")
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        rows, notes = parse_page(page, args.command, year, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO super table: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO super | {total} result | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        for key, value in data["results"][0].items():
            print(key.replace("_", " ").replace("aud", "AUD"), value)
        print(info["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
