#!/usr/bin/env python3
"""Read one Betashares fund table entry for Australian residents' personal reference."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.betashares.com.au"
URL = f"https://{HOST}/fund/"
LICENCE = "Betashares. Australian residents, personal reference only. Redistribution restricted."
HEADERS = ["", "Code", "Fund name", "3m Performance 3 months", "1y Performance 1 year",
           "3y Performance 3 years", "5y Performance 5 years", "10y Performance 10 years", "Cost* Cost*", ""]
PERIODS = ("3_months", "1_year", "3_years_pa", "5_years_pa", "10_years_pa")
BASIS = ("AUD NAV returns after fund fees and costs, distributions reinvested. Excludes investor tax, "
         "brokerage and spread. Periods over one year annualised. Past returns do not predict future returns.")
COST = ("Management fees and costs per annum. Other costs may apply. The issuer names its Geared Australian "
        "Equity Fund as a gross asset value exception to the usual net asset value basis. Cost date unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def cells(row, tag):
    items = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)
    if len(items) != row.count(f"<{tag}") or len(items) != row.count(f"</{tag}>"):
        raise ValueError("unclosed fund cell")
    return [clean(item) for item in items]


def record(row):
    shortcode, = re.findall(r'data-shortcode="([^"]*)"', row)
    name, = re.findall(r'data-name="([^"]*)"', row)
    labels, values = cells(row, "th"), cells(row, "td")
    metrics = re.findall(r'<td[^>]*data-metric="([^"]+)"', row)
    if metrics != ["3m", "1y", "3y", "5y", "10y", "cost"] or re.search(r"<(?:s|strike|del)\b|line-through", row):
        raise ValueError("ambiguous or shifted performance metrics")
    if len(labels) != 2 or not labels[1] or len(values) != 9 or values[0] != shortcode or clean(name) != labels[1]:
        raise ValueError("incomplete or shifted fund row")
    if not shortcode:
        return None
    if not re.fullmatch(r"[A-Z0-9]{2,6}", shortcode):
        raise ValueError("changed fund code")
    if not all(re.fullmatch(r"-?\d+(?:\.\d+)?%|-", v) for v in values[1:6]):
        raise ValueError("unknown performance format")
    if not re.fullmatch(r"\d+(?:\.\d+)?%", values[6]):
        raise ValueError("unknown management cost format")
    returns = {period: None if v == "-" else v for period, v in zip(PERIODS, values[1:6])}
    return dict(code=shortcode, fund=labels[1], performance=returns, management_cost_pa=values[6])


def parse(page, today):
    if "</html>" not in page:
        raise ValueError("truncated page")
    empty_page.no_next_page(page)
    heading, = re.finditer(r"<h2\b[^>]*>\s*All funds\s*\((\d+)\)</h2>", page)
    expected = int(heading[1])
    start = page.index('<table class="funds-table', heading.end())
    table = page[start:page.index("</table>", start)]
    if ("<h2" in page[heading.end():start] or table.count("<table") != 1
            or 'title="Management Costs (p.a.)*"' not in table):
        raise ValueError("missing all-funds table or cost basis")
    rows = re.findall(r"<tr\b.*?</tr>", table, re.S)
    if (len(rows) != expected + 1 or table.count("<tr") != len(rows)
            or table.count("</tr>") != len(rows) or cells(rows[0], "th") != HEADERS):
        raise ValueError("changed columns or incomplete fund listing")
    funds = {}
    for row in rows[1:]:
        item = record(row)
        if item is not None:
            if item["code"] in funds:
                raise ValueError("duplicate fund code")
            funds[item["code"]] = item
    if not expected:
        empty_page.check(page, notice="All funds (0)")
    elif not funds:
        raise ValueError("no published fund codes")
    stamp, = re.findall(r"All fund performance is current as of (\d{1,2} \w+ 20\d\d)\.", page)
    day = datetime.strptime(stamp, "%d %B %Y").date()
    if day > today:
        raise ValueError(f"future performance date {day}")
    offset = page.index("All fund performance is current as of")
    note = clean(page[offset:offset+3500])
    for term in ("Australian dollars", "after fund fees and costs", "reinvestment", "longer than one year are annualised",
                 "Geared Australian Equity Fund", "gross asset value", "net asset value"):
        if term not in note:
            raise ValueError("changed return or cost notes")
    return funds, expected, day.isoformat()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", help="exact fund code, e.g. A200")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Betashares", licence=LICENCE)

    try:
        code = parser.parse_args(argv).code.strip().upper()
        if not re.fullmatch("[A-Z0-9]{2,6}", code):
            raise Invalid("Supply an exact fund code")
        zone = ZoneInfo("Australia/Sydney")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=6_000_000, same_page=True)
        today = datetime.now(zone).date()
        funds, total, stamp = parse(page, today)
        if total and code not in funds:
            raise Invalid("No matching code in the Betashares All funds table")
        details = meta()
        details.update(latest_data=stamp, cost_date=None, source_count=total, uncoded=total - len(funds),
                       total=len(funds and [code]), returned=len(funds and [code]), paging_complete=True, return_basis=BASIS, cost_basis=COST)
        if (today - datetime.fromisoformat(stamp).date()).days > 62:
            details["return_basis"] += " Performance data is over 62 days old."
        if not funds:
            details["note"] = "The All funds table lists no funds. Whether this code exists is unknown."
        return result_envelope([funds[code]] if funds else [], details)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data. Install tzdata.", meta())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Betashares funds: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{licence} | {source_url} | performance {latest_data} | retrieved {retrieved_at}".format(**info))
        if not data["results"]:
            print(info["note"])
        print("{returned} match in {source_count} rows ({uncoded} without codes), listing complete".format(**info))
        for row in data["results"]:
            print("{code} | {fund} | management cost {management_cost_pa} p.a.".format(**row))
            print(" | ".join(f"{key.replace('_', ' ')} {value or 'unknown'}" for key, value in row["performance"].items()))
        print(info["return_basis"], COST)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
