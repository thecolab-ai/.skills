#!/usr/bin/env python3
"""Read the BNZ KiwiSaver Scheme's published unit prices or returns."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.bnz.co.nz/personal-banking/kiwisaver/compare-kiwisaver-funds"
IDS = {"prices": "interim-unit-prices-table", "returns": "fund-performance"}
FUNDS = {"Cash Fund", "First Home Buyer Fund", "Conservative Fund", "Moderate Fund",
         "Default Fund", "Balanced Fund", "Growth Fund", "High Growth Fund"}
PERIODS = ["1 month", "3 months", "6 months", "1 year", "3 years (per annum)",
           "5 years (per annum)", "7 years (per annum)", "10 years (per annum)",
           "Since inception (per annum)"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    if not isinstance(cell, str):
        raise ValueError("Expected text in BNZ table")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def parse(page, command, today):
    key = IDS[command]
    found = re.findall(f'id="{key}" data-component="RichTextTable" data-parameters="([^"]+)"', page)
    if len(found) != 1 or "</html>" not in page or re.search(r'rel=["\x27]next', page, re.I):
        raise ValueError("Missing or incomplete BNZ KiwiSaver table")
    data = json.loads(html.unescape(found[0]))
    if not isinstance(data, dict) or not isinstance(data.get("table"), list):
        raise ValueError("Expected BNZ table data")
    intro = clean(data.get("bodyTextTop"))
    prices = command == "prices"
    prefix = "buy and sell unit prices shown below are for" if prices else "BNZ KiwiSaver Scheme Fund performance to"
    dates = re.findall(prefix + r" (\d{1,2} [A-Za-z]+ \d{4})\b", intro)
    if len(dates) != 1:
        raise ValueError("Missing or ambiguous source date")
    day = datetime.strptime(dates[0], "%d %B %Y").date()
    if day > today:
        raise ValueError("Future BNZ table date")
    width, height = (3, len(FUNDS) + 1) if prices else (len(FUNDS) + 1, len(PERIODS) + 1)
    if len(data["table"]) != height or any(
        not isinstance(row, list) or len(row) != width for row in data["table"]
    ):
        raise ValueError("Incomplete or changed table dimensions")
    header, *rows = [[clean(v) for v in row] for row in data["table"]]
    records = []
    if prices:
        if header != ["Fund type", "Buy", "Sell"] or {r[0] for r in rows} != FUNDS:
            raise ValueError("Changed funds or buy/sell columns")
        note = "NZD per unit. Published prices may not be the latest available or apply to a transaction."
        for fund, buy, sell in rows:
            if not all(re.fullmatch(r"\$ ?\d+\.\d{4}", price) for price in (buy, sell)):
                raise ValueError(f"Invalid unit price for {fund}")
            records.append({"fund": fund, "buy_nzd": buy[1:].strip(), "sell_nzd": sell[1:].strip()})
    else:
        if header[0] or set(header[1:]) != FUNDS or [r[0] for r in rows] != PERIODS:
            raise ValueError("Changed returns periods or funds")
        if "after deducting Management Fees but before deducting tax" not in intro:
            raise ValueError("Changed performance basis")
        inception = re.findall(r"<li><p>(The inception date of the funds,.*?)</p>", page, re.S)
        if len(inception) != 1:
            raise ValueError("Check BNZ fund inception dates")
        note = ("Historical returns after management fees and before tax. Only periods marked per annum "
                "are annualised. " + clean(inception[0]))
        for i, fund in enumerate(header[1:], 1):
            values = [row[i] for row in rows]
            if not all(re.fullmatch(r"-?\d+\.\d+%|n/a", v) for v in values) or "n/a" in values[:4]:
                raise ValueError(f"Missing or invalid performance for {fund}")
            records.append({"fund": fund, "returns": dict(zip(PERIODS, values))})
    if (today - day).days > (10 if prices else 62):
        note = "Possibly stale data. " + note
    return day.isoformat(), note, records


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in IDS:
        cmd = sub.add_parser(name, allow_abbrev=False)
        cmd.add_argument("--json", action="store_true")
        cmd.add_argument("--fund", help="Exact name, with optional Fund suffix")
    def meta(day=None):
        return provenance(URL, "Bank of New Zealand", licence="© Bank of New Zealand, website terms apply",
                          latest_data=day)

    try:
        args = parser.parse_args(argv)
        fund = None
        if args.fund is not None:
            query = " ".join(args.fund.casefold().split()).removesuffix(" fund")
            fund = next((f for f in FUNDS if f.casefold() == query + " fund"), None)
            if not fund:
                raise InputError("Choose one of " + ", ".join(sorted(FUNDS)))
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.bnz.co.nz"}, timeout=10, max_bytes=2_000_000)
        day, note, rows = parse(page, args.command, datetime.now(NZ).date())
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, meta(), retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code

    results = [r for r in rows if fund is None or r["fund"] == fund]
    info = dict(meta(day), note=note, total_funds=len(rows), returned=len(results), complete=True)
    if args.json:
        print(json.dumps(result_envelope(results, info), ensure_ascii=False))
    else:
        print(f"BNZ KiwiSaver {args.command} | {day} NZ | {len(results)} of {len(rows)} funds (complete table read)")
        print(note)
        for row in results:
            if args.command == "prices":
                print(f"{row['fund']}: buy ${row['buy_nzd']}  sell ${row['sell_nzd']}")
            else:
                print(row["fund"])
                for label, value in row["returns"].items():
                    print(f"  {label}: {value}")
        print(f"{URL} | Retrieved {info['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
