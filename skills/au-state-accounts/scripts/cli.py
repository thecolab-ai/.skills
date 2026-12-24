#!/usr/bin/env python3
"""Read annual gross state product and income growth from the ABS State Accounts."""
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

URL = ("https://www.abs.gov.au/statistics/economy/national-accounts/"
       "australian-national-accounts-state-accounts/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
          "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
          "ACT": "Australian Capital Territory"}
STATES["AU"] = "Australia"
STATE_LABELS = [*list(STATES)[:-1], "Australia"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def cells(row, tag):
    if (row.tag != "tr" or len(row) != 11 or any(c.tag != tag or len(c) or "rowspan" in c.attrib
                                                or "colspan" in c.attrib for c in row)):
        raise ValueError("Unexpected columns")
    return [(c.text or "").strip() for c in row]


def parse_page(page, today):
    period, = re.findall(r'Reference period</div><div class="field__item">(\d{4}-\d{2}) financial year</div>', page)
    stamp, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    released = datetime.strptime(stamp, "%d/%m/%Y").date()
    start = int(period[:4])
    if (period[-2:] != f"{(start + 1) % 100:02d}" or released.year != start + 1 or released.month < 7
            or released > today or 'rel="next"' in page or "pager__item--next" in page):
        raise ValueError("Inconsistent period, release date or paging")
    scheduled = re.findall(r"Next Release (\d{1,2}/\d{1,2}/\d{4})", page)
    upcoming = min((datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled), default=None)
    if (upcoming and upcoming <= released) or (not upcoming and "Next release</span> Unknown" not in page):
        raise ValueError("Unrecognised release schedule")
    match, = re.finditer(r"<table\b[^>]*>\s*<caption>Key aggregates,.*?</table>", page, re.S)
    table = ET.fromstring(match[0].replace("&nbsp;", " "))
    if ([e.tag for e in table] != ["caption", "thead", "tbody"]
            or " ".join((table[0].text or "").split()) != f"Key aggregates, {period} % change"
            or len(table[1]) != 1 or cells(table[1][0], "th") != ["", "", *STATE_LABELS]):
        raise ValueError("Changed dates, columns or units")
    volume, gsp, per_capita, income, current, nominal = table[2]
    for row, expected in [(volume, "Chain volume measures (a)"), (current, "Current price values")]:
        if (row.tag != "tr" or len(row) != 1 or row[0].tag != "td" or len(row[0])
                or row[0].get("colspan") != "11" or row[0].text != expected):
            raise ValueError("Changed price basis")
    notes = page[match.end():].split("<table", 1)[0].split("</ol>", 1)[0]
    reference, = re.findall(r"Reference year for chain volume measures is (\d{4}-\d{2})\.", notes)
    if (reference != f"{start-1}-{start % 100:02d}" or "Population estimates are as published" not in notes
            or "and ABS projections." not in notes):
        raise ValueError("Changed chain volume or population basis")
    rows = [dict(state=key, area=name) for key, name in STATES.items()]
    for row, label, key in [
        (gsp, "GSP", "gsp_volume_percent"),
        (per_capita, "GSP per capita (b)", "gsp_per_capita_volume_percent"),
        (income, "Real Gross State Income", "real_gross_state_income_percent"),
        (nominal, "GSP", "gsp_current_price_percent"),
    ]:
        blank, heading, *values = cells(row, "td")
        if blank or heading != label or not all(re.fullmatch(r"-?\d{1,2}\.\d", v) for v in values):
            raise ValueError("Unexpected measure or missing annual change")
        for record, value in zip(rows, values, strict=True):
            record[key] = value
    meta = dict(latest_data=period, released=released.isoformat(), chain_volume_reference=reference,
                next_release=upcoming.isoformat() if upcoming else None,
                possibly_stale=(today - released).days >= 365 or bool(upcoming and today >= upcoming),
                unit="annual percentage change", population_basis="ABS population estimates and projections")
    return rows, meta


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", choices=STATES, type=str.upper, help="state code, AU for Australia")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if args.state is None or r["state"] == args.state]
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
        code, message = 6, f"Cannot verify ABS State Accounts: {exc}"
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
        print("ABS State Accounts | {latest_data} | released {released} | {returned}/{total} areas".format(**info))
        print("Next release", info["next_release"] or "unknown")
        if info["possibly_stale"]:
            print("Possibly stale. Check for an updated release.")
        print("{unit} | chain volume reference {chain_volume_reference} | {population_basis}".format(**info))
        for row in result["results"]:
            print(("{area} | GSP volume {gsp_volume_percent}% | volume per capita {gsp_per_capita_volume_percent}%"
                   " | real gross state income {real_gross_state_income_percent}%"
                   " | GSP current prices {gsp_current_price_percent}%").format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
