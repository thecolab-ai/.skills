#!/usr/bin/env python3
"""Read NSW property transfer duty schedules by financial year."""
import argparse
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
URL = ("https://www.revenue.nsw.gov.au/taxes-duties-levies-royalties/transfer-duty/"
       "understanding-transfer-duty/calculate-transfer-duty")
PAST = URL + "/past-thresholds-and-rates"
TERMS = "© State of New South Wales. Unamended personal, in-house or non-commercial use only."
NOTE = ("Published AUD schedules only. Premium duty concerns residential property above the threshold. "
        "Check mixed use and large land rules. Excludes concessions and surcharge purchaser duty.")
GENERAL = ["Thresholds for dutiable value", "Transfer duty rates"]
PREMIUM = ["Premium threshold for dutiable value", "Premium rate"]
HISTORICAL = ["Period", "Dutiable property value", "Premium rates"]
MONEY = r"\$(?:0|[1-9]\d{0,2}(?:,\d{3})*)"
RATE = r"\$\d{1,2}\.\d{2} for every \$100"
TABLE = r"<table\b[^>]*>.*?</table>"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(raw, headings):
    root = ET.fromstring(raw.replace("&nbsp;", " "))
    if [node.tag for node in root] != ["thead", "tbody"] or len(root[0]) != 1:
        raise ValueError("Unexpected table sections")
    values = []
    for row, tag in [(root[0][0], "th"), *((r, "td") for r in root[1])]:
        if (row.tag != "tr" or [c.tag for c in row] != [tag] * len(headings)
                or any("colspan" in c.attrib or "rowspan" in c.attrib for c in row)):
            raise ValueError("Incomplete duty table")
        values.append([" ".join(" ".join(c.itertext()).split()) for c in row])
    if values.pop(0) != headings or not values:
        raise ValueError("Missing or changed rate headings")
    return values


def number(text):
    return int(text[1:].replace(",", ""))


def schedule(start, rows, premium):
    result = []
    previous = None
    if len(rows) < 2:
        raise ValueError("Incomplete transfer duty scale")
    for i, (band, rate) in enumerate(rows):
        if i == len(rows) - 1:
            if band != f"Over {previous}":
                raise ValueError("Missing or changed upper bracket")
        else:
            low, high = band.split(" to ")
            if (not re.fullmatch(MONEY, low) or not re.fullmatch(MONEY, high) or number(high) <= number(low)
                    or number(low) != (number(previous) + 1 if previous else 0)):
                raise ValueError("Overlapping or missing duty brackets")
        if previous is None:
            pattern = RATE + r" \((?:the minimum is |minimum )" + MONEY + r"\)"
            if start == "2023-07-01":
                pattern += " Minimum duty of " + MONEY + " prior to 1 February 2024"
        else:
            pattern = MONEY + " plus " + RATE + " over " + re.escape(previous)
        if not re.fullmatch(pattern, rate):
            raise ValueError("Changed minimum, rate or threshold wording")
        result.append(dict(effective_from=start, kind="general", dutiable_value=band, duty_rate=rate))
        if i < len(rows) - 1:
            previous = high
    threshold, rate = premium
    amount = threshold.removeprefix("Over ")
    if (not re.fullmatch(MONEY, amount) or number(amount) <= number(previous)
            or not re.fullmatch(MONEY + " plus " + RATE + " over " + re.escape(amount) + r"\.?", rate)):
        raise ValueError("Unexpected premium rate or threshold")
    return result + [dict(effective_from=start, kind="premium", dutiable_value=threshold, duty_rate=rate)]


def archived(page, year):
    titles = re.findall(r"<h3>(From [^<]+)</h3>\s*(?:(?!<h3>|<table).)*?(" + TABLE + ")", page, re.S)
    blocks = dict(titles)
    if len(titles) != len(blocks) or len(titles) != page.count("<h3>From "):
        raise ValueError("Missing or duplicate rate tables")
    raw, = [t for t in re.findall(TABLE, page, re.S) if "Premium rates" in t]
    rates = table(raw, HISTORICAL)
    premiums = {date: (value, rate) for date, value, rate in rates if date.startswith("From ")}
    if (len(premiums) != sum(r[0].startswith("From ") for r in rates) or premiums.keys() != blocks.keys()
            or any(not v.startswith("Over ") for v, _ in premiums.values())):
        raise ValueError("Premium periods differ from general rates")
    starts = {datetime.strptime(k, "From %d %B %Y").date(): k for k in blocks}
    selected = sorted(d for d in starts if d.year - (d.month < 7) == year)
    if (not selected or selected[0].isoformat() != f"{year}-07-01"
            or (year == 2021 and "From 1 February 2022" not in blocks)):
        raise ValueError("Missing archived schedule for requested year")
    return [row for d in selected for row in schedule(d.isoformat(), table(blocks[starts[d]], GENERAL),
                                                     premiums[starts[d]])]


def parse(page, year, current, today):
    (stamp, label), = re.findall(r'Last updated: <time datetime="([\d-]+)">([^<]+)</time>', page)
    updated = datetime.strptime(label, "%d %B %Y").date()
    if (updated.isoformat() != stamp or updated > today or updated.year < year
            or 'rel="next"' in page or "class=\"pagination" in page):
        raise ValueError("Unexpected update date or paging")
    if current:
        general, premium = re.findall(TABLE, page, re.S)
        period = f"{year}/{year+1} financial year"
        if (page.count("The rates for the " + period) != 1
                or page.count("The premium threshold and rate for the " + period) != 1):
            raise ValueError("Current schedules stale or inconsistent")
        extra, = table(premium, PREMIUM)
        rows = schedule(f"{year}-07-01", table(general, GENERAL), extra)
    else:
        rows = archived(page, year)
    return rows, stamp


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="YYYY-YY starting in 2019, or current")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        latest = today.year - (today.month < 7)
        if args.year == "current":
            year = latest
        elif re.fullmatch(r"\d{4}-\d{2}", args.year):
            year = int(args.year[:4])
            if not 2019 <= year <= latest or args.year[-2:] != f"{(year+1) % 100:02d}":
                raise InputError("Use a financial year from 2019-20 through the current year")
        else:
            raise InputError("Use YYYY-YY or current")
        url = URL if year == latest else PAST
        page = nzfetch.fetch_text(url, allowed_hosts={"www.revenue.nsw.gov.au"}, timeout=14, max_bytes=700000)
        rows, stamp = parse(page, year, year == latest, today)
        meta = dict(provenance(url, OWNER, licence=TERMS), latest_data=stamp, page_updated=stamp,
                    financial_year=f"{year}-{(year+1) % 100:02d}", currency="AUD", scope=NOTE,
                    total=len(rows), returned=len(rows), complete_page=True)
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify NSW duty schedule: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Revenue NSW | {financial_year} | updated {page_updated} | {total} rows".format(**data["meta"]))
        print(NOTE)
        for row in data["results"]:
            print("{effective_from} | {kind} | {dutiable_value} | {duty_rate}".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**data["meta"]))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
