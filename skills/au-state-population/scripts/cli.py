#!/usr/bin/env python3
"""Read ABS state and territory population estimates and annual changes."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.abs.gov.au/statistics/people/population/"
       "national-state-and-territory-population/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
          "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
          "ACT": "Australian Capital Territory"}
COMPONENTS = {
    "Natural increase": ("Births", "Deaths"),
    "Net interstate migration": ("Interstate arrivals", "Interstate departures"),
    "Net overseas migration": ("Overseas arrivals", "Overseas departures"),
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, caption, headings, names):
    # Select by exact caption and verify both axes before assigning any units.
    fragments = re.findall(r"<table\b[^>]*>\s*<caption>" + re.escape(caption) + r"</caption>.*?</table>", page, re.S)
    if len(fragments) != 1 or "<!" in fragments[0]:
        raise ValueError(f"Expected one table for {caption}")
    root = ET.fromstring(fragments[0].replace("&nbsp;", " "))
    if [node.tag for node in root] != ["caption", "thead", "tbody"] or len(root[1]) != 1:
        raise ValueError("Unexpected table sections")
    cells = []
    for i, row in enumerate([root[1][0], *root[2]]):
        if row.tag != "tr" or any((len(c) and c.tag == "td") or c.tag != ("th" if not i or not j else "td")
                                   for j, c in enumerate(row)):
            raise ValueError("Unexpected table cell")
        values = [" ".join("".join(c.itertext()).split()) for c in row]
        if len(values) != len(headings) + 1:
            raise ValueError("Unexpected number of columns")
        cells.append(values)
    if cells[0] != ["", *headings] or [row[0] for row in cells[1:]] != list(names):
        raise ValueError(f"Unexpected headers or rows for {caption}")
    return [row[1:] for row in cells[1:]]


def count(value):
    if not re.fullmatch(r"-?(?:0|[1-9]\d{0,2}(?:,\d{3})*)", value):
        raise ValueError("Invalid or missing person count")
    return int(value.replace(",", ""))


def parse_page(page, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next Release (\d{2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    next_release = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    date_label, = re.findall(r"<caption>Annual population change at ([^<]+)</caption>", page)
    end = datetime.strptime(date_label, "%d %B %Y").date()
    if (end.strftime("%B %Y") != period or (end.month, end.day) not in [(3, 31), (6, 30), (9, 30), (12, 31)]
            or not end < released <= today or next_release <= released):
        raise ValueError("Inconsistent ABS period or release dates")
    if f"For the year ending {date_label}" not in page or "pager__item--next" in page:
        raise ValueError("Missing annual period or unexpected paging")

    populations = table(page, "Annual population change at " + date_label,
                        [f"Population at {date_label} ('000)", "Change over previous year ('000)",
                         "Change over previous year (%)"], [*STATES.values(), "Australia (a)"])
    components = table(page, "Components of annual population growth", list(COMPONENTS),
                       ["NSW", "Vic.", "Qld", "SA", "WA", "Tas.", "NT", "ACT"])
    flows = {net: table(page, net + " by state and territory - annual",
                        ["NSW", "Vic", "Qld", "SA", "WA", "Tas", "NT", "ACT"], [*pair, net])
             for net, pair in COMPONENTS.items()}
    results = []
    for i, (code, name) in enumerate(STATES.items()):
        population, change, growth = populations[i]
        if (not all(re.fullmatch(r"-?\d+\.\d", x) for x in populations[i])
                or Decimal(population) <= 0):
            raise ValueError(f"Invalid population data for {code}")
        row = dict(code=code, state=name, population_thousands=population,
                   annual_change_thousands=change, annual_change_percent=growth)
        totals = [count(value) for value in components[i]]
        if abs(sum(totals) - Decimal(change) * 1000) > 50:
            raise ValueError(f"Annual change inconsistent with components for {code}")
        for (net, pair), expected in zip(COMPONENTS.items(), totals):
            plus, minus, balance = [count(values[i]) for values in flows[net]]
            if min(plus, minus) < 0 or plus - minus != balance or balance != expected:
                raise ValueError(f"Inconsistent {net} for {code}")
            for label, value in zip([*pair, net], [plus, minus, balance]):
                row[label.lower().replace(" ", "_")] = value
        results.append(row)
    notes = dict(latest_data=end.isoformat(), released=released.isoformat(), next_release=next_release.isoformat(),
                 release_due=today >= next_release, flow_units="people over year ending on latest_data",
                 scope="Estimates subject to revision. Eight states and territories only. Excludes Other Territories.")
    return results, notes


def lookup(argv):
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True).add_parser("annual", help="read annual state figures")
    cmd.add_argument("--state", choices=STATES, type=str.upper, help="state or territory code")
    cmd.add_argument("--json", action="store_true", help="machine-readable output")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.state or args.state == r["code"]]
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
        code, message = 6, f"Cannot verify ABS population data: {exc}"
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
        print("ABS | year ending {latest_data} | released {released} | next release {next_release}".format(**info))
        if info["release_due"]:
            print("New release due. Current figures unknown.")
        print("{returned} of {total} jurisdictions. {scope}".format(**info))
        for row in result["results"]:
            print("{state} | population {population_thousands} thousand | annual change "
                  "{annual_change_thousands} thousand ({annual_change_percent}%)".format(**row))
            print("  People | births {births}, deaths {deaths}, natural increase {natural_increase}".format(**row))
            for flow in ["interstate", "overseas"]:
                print(f"  {flow.title()} | arrivals {row[flow + '_arrivals']}, departures "
                      f"{row[flow + '_departures']}, net {row['net_' + flow + '_migration']} people")
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
