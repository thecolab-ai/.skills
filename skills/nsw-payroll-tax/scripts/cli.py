#!/usr/bin/env python3
"""Read standard annual and monthly NSW payroll tax thresholds."""
import argparse
import calendar
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from provenance import provenance, result_envelope, error_envelope
import nzfetch

OWNER = "Revenue NSW"
URL = ("https://www.revenue.nsw.gov.au/taxes-duties-levies-royalties/payroll-tax/"
       "lodge-and-pay-returns/thresholds-and-rates")
TERMS = "© State of New South Wales. Unamended personal, in-house or non-commercial use only."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, title, headings):
    raw, = re.findall(r"<h2>" + re.escape(title) + r"</h2>\s*(<table\b[^>]*>.*?</table>)", page, re.S)
    root = ET.fromstring(raw.replace("&ndash;", "–").replace("&nbsp;", " "))
    if [node.tag for node in root] != ["thead", "tbody"] or len(root[0]) != 1:
        raise ValueError("Unexpected table sections")
    values = []
    for row, tag in [(root[0][0], "th"), *((r, "td") for r in root[1])]:
        if (row.tag != "tr" or [c.tag for c in row] != [tag] * len(headings)
                or any(len(c) or "colspan" in c.attrib or "rowspan" in c.attrib for c in row)):
            raise ValueError("Incomplete threshold table")
        values.append([" ".join((c.text or "").split()) for c in row])
    if values.pop(0) != headings or not values:
        raise ValueError("Missing or changed rate headings")
    return values


def money(value):
    if not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})+", value):
        raise ValueError("Unexpected dollar threshold")
    return int(value[1:].replace(",", ""))


def period(start):
    return f"{start}-{(start+1) % 100:02d}"


def parse(page, today):
    (stamp, label), = re.findall(r'Last updated: <time datetime="([\d-]+)">([^<]+)</time>', page)
    updated = datetime.strptime(label, "%d %B %Y").date()
    first = today.year - (today.month < 7)
    if (updated.isoformat() != stamp or updated > today or updated.year < first
            or 'rel="next"' in page or "class=\"pagination" in page):
        raise ValueError("Unexpected update date or paging")
    annual = []
    for i, (dates, amount, rate) in enumerate(table(page, "Annual tax-free threshold and tax rate",
                                                   ["Tax year", "Tax-free threshold", "Tax rate"])):
        year = first - i
        if dates != f"1 July {year} – 30 June {year+1}" or not re.fullmatch(r"\d{1,2}\.\d{1,2}%", rate):
            raise ValueError("Stale, missing or unexpected annual rates")
        annual.append(dict(financial_year=period(year), tax_year=dates, tax_free_threshold_aud=money(amount),
                           tax_rate_percent=rate[:-1]))
    title, = re.findall(r"<h2>(Monthly threshold for the [^<]+)</h2>", page)
    if title != f"Monthly threshold for the {period(first)} financial year":
        raise ValueError("Monthly threshold period disagrees with annual table")
    days = [29 if calendar.isleap(first + 1) else 28, 30, 31]
    monthly = []
    for day, (label, amount) in zip(days, table(page, title, ["Days in the month", "Threshold"]), strict=True):
        if label != str(day):
            raise ValueError("Missing or changed month length")
        monthly.append(dict(financial_year=period(first), days=day, registration_threshold_aud=money(amount)))
    amounts = [row["registration_threshold_aud"] for row in monthly]
    if not amounts[0] < amounts[1] < amounts[2]:
        raise ValueError("Inconsistent monthly thresholds")
    return annual, monthly, stamp


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("period", help="annual, monthly or YYYY-YY for one published annual row")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.period not in ("annual", "monthly") and not re.fullmatch(r"\d{4}-\d{2}", args.period):
            raise InputError("Use annual, monthly or YYYY-YY")
        page = nzfetch.fetch_text(url, allowed_hosts={"www.revenue.nsw.gov.au"}, timeout=14, max_bytes=700000)
        annual, monthly, stamp = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        if args.period == "monthly":
            rows = matches = monthly
            scope = "Monthly registration thresholds, current financial year only"
        else:
            rows = annual
            matches = [r for r in rows if args.period in ("annual", r["financial_year"])]
            scope = "Standard annual tax-free thresholds and tax rates"
        if not matches:
            raise InputError("No matching financial year on this page. Use annual for published years.")
        meta = dict(provenance(url, OWNER, licence=TERMS), latest_data=stamp, page_updated=stamp,
                    scope=scope, currency="AUD", total=len(rows), returned=len(matches), complete_page=True,
                    limits="NSW and total Australian wages matter. Grouping, interstate wages and part-year employment can affect entitlement.")
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify NSW payroll tax thresholds: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Revenue NSW | {scope} | updated {page_updated} | {returned}/{total} rows".format(**data["meta"]))
        print(data["meta"]["limits"])
        for row in data["results"]:
            if "days" in row:
                print("{financial_year} | {days} days | AUD {registration_threshold_aud}".format(**row))
            else:
                print("{tax_year} | AUD {tax_free_threshold_aud} | {tax_rate_percent}%".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**data["meta"]))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
