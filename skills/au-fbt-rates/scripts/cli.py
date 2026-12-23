#!/usr/bin/env python3
"""Read selected ATO fringe benefits tax rates for the year ending 31 March."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.ato.gov.au/tax-rates-and-codes/fringe-benefits-tax-rates-and-thresholds"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(" ".join(cell.itertext()).split())


def header(page, expected, today):
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    (label, stamp), = re.findall(r'data-testid="date"><strong>(Published|Last updated) </strong>([^<]+)</p>', page)
    day = datetime.strptime(stamp, "%d %B %Y").date()
    if (day > today or title != expected or not page.rstrip().endswith("</html>")
            or re.search(r"""rel=["']next""", page, re.I)):
        raise ValueError("Incomplete or unexpected ATO page")
    return label, day.isoformat()


def table(page, title, columns):
    matches = []
    for raw in re.findall(r"<table\b.*?</table>", page, re.S):
        caption = re.search(r"<caption>(.*?)</caption>", raw, re.S)
        if not caption or title not in caption[1]:
            continue
        tree = ET.fromstring(raw)
        if clean(tree[0]) != title or [el.tag for el in tree] != ["caption", "tbody"]:
            raise ValueError(f"Unexpected {title} structure")
        records = []
        for row in tree[1]:
            if (row.tag != "tr" or len(row) != len(columns)
                    or any(c.tag not in ("th", "td") or "rowspan" in c.attrib or "colspan" in c.attrib for c in row)):
                raise ValueError(f"Invalid {title} row")
            records.append([clean(c) for c in row])
        heading, *body = records
        if heading != columns or not body:
            raise ValueError(f"Missing columns or values in {title}")
        matches.append(body)
    result, = matches
    return result


def number(value, pattern):
    match = re.fullmatch(pattern, value)
    if not match:
        raise ValueError("Invalid ATO amount or unit")
    return match[1].replace(",", "")


def parse_page(page, year, today):
    label, stamp = header(page, "Fringe benefits tax - rates and thresholds", today)
    page = page.replace("&nbsp;", " ")
    title, = re.findall(r"Table 1: FBT rate for years ending 31 March (20\d\d) to 31 March (20\d\d)", page)
    start, end = map(int, title)
    if not 1 <= end - start <= 20:
        raise ValueError("Invalid FBT coverage")
    years = list(map(str, range(start, end + 1)))
    span = "31 March " + ", ".join(years[:-1]) + " and " + years[-1]
    caption = f"Table 1: FBT rate for years ending 31 March {start} to 31 March {end}"
    (period, rate), = table(page, caption, ["FBT year", "FBT rate"])
    if period != "Ending " + span:
        raise ValueError("FBT rate years do not match title")
    row = dict(fbt_year_ending=year + "-03-31", fbt_percent=number(rate, r"(\d{1,2}(?:\.\d+)?)%"))
    for kind in (1, 2):
        factor = f"Type {kind} gross-up rate"
        (when, percent, value), = table(page, f"Table {kind + 1}: FBT {factor}", ["FBT year", "FBT rate", factor])
        if (when, percent) != (period, rate):
            raise ValueError("Inconsistent gross-up years or rates")
        row[f"type_{kind}_factor"] = number(value, r"([1-9]\.\d{4})")
    if float(row["type_1_factor"]) <= float(row["type_2_factor"]):
        raise ValueError("Gross-up factor order changed")

    (taxable, threshold), (gross, minimum) = table(page, "Table 4: Reportable fringe benefits thresholds", [
        "Threshold for reporting on income statements or payment summaries", "FBT years ending " + span])
    if (taxable != "Taxable value" or gross != "Minimum grossed-up value"
            or "Reportable fringe benefits are grossed-up using the lower gross-up rate." not in page):
        raise ValueError("Changed reporting basis")
    dollars = r"\$([1-9]\d{0,2}(?:,\d{3})*)"
    row["reportable_taxable_value_exceeds_aud"] = number(threshold, "Exceeds " + dollars)
    row["minimum_grossed_up_aud"] = number(minimum, dollars)
    for caption, col, field, pattern in [
        ("Table 6: Record keeping exemption threshold", "Threshold", "record_keeping_exemption_aud", dollars),
        ("Table 9: Car parking threshold", "Threshold", "car_parking_threshold_aud", r"\$([1-9]\d{0,2}\.\d{2})"),
        ("Table 10: Statutory or benchmark interest rate", "Interest rate", "benchmark_interest_percent", r"(\d{1,2}\.\d{2})%"),
    ]:
        values = table(page, caption, ["FBT year ending", col])
        if [date for date, _ in values] != ["31 March " + y for y in reversed(years)]:
            raise ValueError(f"Missing or duplicate year in {caption}")
        amounts = {y: number(v, pattern) for y, (_, v) in zip(years, reversed(values))}
        if year in amounts:
            row[field] = amounts[year]
    if year not in years:
        raise InputError(f"FBT year ending 31 March {year} not listed. Coverage {start} to {end}.")
    warning = "Latest listed FBT year has ended. Check for an update." if today.isoformat() > f"{end}-03-31" else None
    return [row], dict(latest_data=stamp, date_label=label, available_ending_years=years, warning=warning,
                       total=len(years), returned=1, complete_page=True,
                       reporting_basis="Certain benefits only. Reporting uses the lower Type 2 factor.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="YYYY ending 31 March")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        year = parser.parse_args(argv).year
        if not re.fullmatch(r"20\d\d", year):
            raise InputError("Supply the FBT year ending 31 March as YYYY")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(url, allowed_hosts={"www.ato.gov.au"}, timeout=12, max_bytes=2_000_000)
        rows, notes = parse_page(page, year, today)
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError, OverflowError) as exc:
        code, message = 6, f"Cannot verify ATO FBT tables: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO FBT year ending {fbt_year_ending} | Tax {fbt_percent}% | Type 1 factor {type_1_factor}"
              " | Type 2 factor {type_2_factor}\nReporting if taxable value exceeds AUD {reportable_taxable_value_exceeds_aud}"
              " | Minimum grossed-up AUD {minimum_grossed_up_aud}\nRecord keeping exemption threshold AUD"
              " {record_keeping_exemption_aud} | Car parking threshold AUD {car_parking_threshold_aud}"
              " | Benchmark interest {benchmark_interest_percent}%".format(**data["results"][0]))
        print("{reporting_basis} 1 of {total} years.".format(**info))
        if info["warning"]:
            print(info["warning"])
        print("{source_url} | {date_label} {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
