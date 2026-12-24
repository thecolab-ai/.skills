#!/usr/bin/env python3
"""Read the latest ABS Wage Price Index changes by industry, state or sector."""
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

URL = ("https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/"
       "wage-price-index-australia/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
          "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
          "ACT": "Australian Capital Territory"}
STATES["AU"] = "Australia"
STATE_LABELS = [*list(STATES)[:-1], "Australia"]
INDUSTRIES = [
    "Mining", "Manufacturing", "Electricity, gas, water and waste services", "Construction",
    "Wholesale trade", "Retail trade", "Accommodation and food services", "Transport, postal and warehousing",
    "Information media and telecommunications", "Financial and insurance services", "Rental, hiring and real estate services",
    "Professional, scientific and technical services", "Administrative and support services",
    "Public administration and safety", "Education and training", "Health care and social assistance",
    "Arts and recreation services", "Other services", "All industries",
]
MEASURE = "Total hourly rates of pay excluding bonuses"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, caption, headings, original=False):
    pattern = r"<table\b[^>]*>\s*<caption>" + re.escape(caption) + r"</caption>.*?</table>"
    match, = re.finditer(pattern, page, re.S)
    if original:
        note = "<li>Index series is original, total hourly rates of pay excluding bonuses.</li>"
        if note not in page[match.end():].split("<table", 1)[0]:
            raise ValueError("Missing original series footnote")
    root = ET.fromstring(match[0].replace("&nbsp;", " ").replace("<br>", " "))
    if [node.tag for node in root] != ["caption", "thead", "tbody"] or len(root[1]) != 1:
        raise ValueError("Unexpected table sections")
    header = root[1][0]
    if [cell.tag for cell in header] != ["th"] * len(headings) or values(header) != headings:
        raise ValueError("Changed dates, columns or units")
    return root[2]


def values(row):
    if row.tag != "tr" or any(len(cell) or "colspan" in cell.attrib for cell in row):
        raise ValueError("Unexpected table structure")
    return [" ".join((cell.text or "").split()) for cell in row]


def movement(quarterly, annual, basis, **label):
    if not all(re.fullmatch(r"-?\d{1,2}\.\d", value) for value in (quarterly, annual)):
        raise ValueError("Missing or invalid wage movement")
    return dict(**label, quarterly_percent=quarterly, annual_percent=annual, basis=basis)


def breakdown(page, kind):
    state = kind == "state"
    name = "states and territories" if state else "industries"
    body = table(page, f"Annual and quarterly movement - {name} (a)",
                 ["", "Annual change (%)", "Quarterly change (%)"], original=True)
    records = []
    for row, expected in zip(body, STATE_LABELS if state else INDUSTRIES, strict=True):
        label, annual, quarterly = values(row)
        if label != expected or [c.tag for c in row] != ["th", "td", "td"]:
            raise ValueError("Unexpected state or industry")
        unit = dict(state="AU" if label == "Australia" else label) if state else dict(industry=label)
        records.append(movement(quarterly, annual, "Original", **unit))
    return records


def sectors(page, month):
    previous = month.replace(year=month.year - 1, month=12) if month.month == 3 else month.replace(month=month.month - 3)
    year_ago = month.replace(year=month.year - 1)
    suffix = month.strftime(" to %b Qtr %Y(a) (% change)")
    body = table(page, MEASURE, ["", "", previous.strftime("%b Qtr %Y") + suffix,
                                 year_ago.strftime("%b Qtr %Y") + suffix])
    if len(body) != 9:
        raise ValueError("Incomplete sector table")
    rows = []
    for i, row in enumerate(body):
        cells = values(row)
        tags = [c.tag for c in row]
        if i % 3 == 0:
            basis = ["Trend(b)", "Seasonally adjusted(c)", "Original"][i // 3]
            if tags[:1] != ["th"] or cells.pop(0) != basis or row[0].get("rowspan") != "3":
                raise ValueError("Unexpected sector basis")
            tags.pop(0)
        label, quarterly, annual = cells
        if tags != ["th", "td", "td"] or label != ["Australia", "Private sector", "Public sector"][i % 3]:
            raise ValueError("Changed sector order")
        rows.append(movement(quarterly, annual, basis.split("(")[0], sector=label))
    return rows


def parse_page(page, kind, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next Release (\d{2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    next_release = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    month = datetime.strptime(period, "%B %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    if month.month not in (3, 6, 9, 12) or (released - month).days > 120 or (next_release - released).days > 135:
        raise ValueError("Unexpected quarterly release interval")
    states = breakdown(page, "state")
    industries = breakdown(page, "industry")
    groups = sectors(page, month)
    for field in ("quarterly_percent", "annual_percent"):
        if not states[-1][field] == industries[-1][field] == groups[6][field]:
            raise ValueError("Inconsistent original national estimates")
    notes = dict(latest_data=month.strftime("%Y-%m"), released=released.isoformat(),
                 next_release=next_release.isoformat(), release_due=today >= next_release,
                 measure=MEASURE, unit="percent change", breakdown=kind)
    return {"state": states, "industry": industries, "sector": groups}[kind], notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("breakdown", choices=("state", "industry", "sector"))
    parser.add_argument("--match", help="exact state code or industry or sector substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        state = args.breakdown == "state"
        query = args.match.strip() if args.match is not None else None
        if query == "" or (query and state and query.upper() not in STATES):
            raise InputError("Supply an industry or sector term or a state code including AU for national")
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, args.breakdown, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = rows
        if query:
            selected = ([r for r in rows if query.upper() == r["state"]] if state else
                        [r for r in rows if query.casefold() in r[args.breakdown].casefold()])
            if not selected:
                raise InputError("No matching row. Omit --match for the published list.")
        return result_envelope(selected, dict(provenance(URL, OWNER, licence=TERMS), **notes,
                                              returned=len(selected), total=len(rows), complete_page=True))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify ABS wage movements: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS))


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        info = result["meta"]
        print("ABS | WPI quarter ending {latest_data} | released {released} | next release {next_release}".format(**info))
        if info["release_due"]:
            print("New release due. Current figures unknown.")
        print("{measure} | {unit} | {returned} of {total} rows by {breakdown}".format(**info))
        for row in result["results"]:
            print(row[info["breakdown"]], "| {basis} | quarterly {quarterly_percent}% | annual {annual_percent}%".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
