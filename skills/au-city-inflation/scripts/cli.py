#!/usr/bin/env python3
"""Read the latest ABS CPI tables for Australian capitals."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/"
       "consumer-price-index-australia/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
CITIES = "Sydney Melbourne Brisbane Adelaide Perth Hobart Darwin Canberra".split()
AREAS = CITIES + ["Weighted average of eight capital cities"]
GROUPS = ["All groups", "Food & non-alcoholic beverages", "Alcohol & tobacco",
          "Clothing & footwear", "Housing", "Furnishings, household equipment and services",
          "Health", "Transport", "Communication", "Recreation & culture", "Education",
          "Insurance & financial services"]
BASE = "September 2025 = 100.0"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, caption, headings, names):
    fragments = re.findall(r"<table\b[^>]*>\s*<caption>" + re.escape(caption) + r"</caption>.*?</table>", page, re.S)
    if len(fragments) != 1 or "<!" in fragments[0]:
        raise ValueError(f"Expected one table for {caption}")
    root = ET.fromstring(fragments[0].replace("&nbsp;", " "))
    if [node.tag for node in root] != ["caption", "thead", "tbody"]:
        raise ValueError("Unexpected table sections")
    body = []
    for section, expected in zip(root[1:], (headings, names)):
        if len(section) != len(expected):
            raise ValueError("Unexpected number of rows")
        for row, label in zip(section, expected):
            header = section.tag == "thead"
            if row.tag != "tr" or any(len(c) or c.tag != ("th" if header or not j else "td")
                                      for j, c in enumerate(row)):
                raise ValueError("Unexpected table cell")
            values = [" ".join((c.text or "").split()) for c in row]
            if header:
                if values != label:
                    raise ValueError("Unexpected column labels or periods")
            elif len(values) != len(headings[-1]) or values[0] != label:
                raise ValueError("Changed row or width")
            else:
                body.append(values[1:])
    return body


def parse_page(page, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    schedule = re.findall(r"Next Release ([^<]+)", page)
    next_release = min(datetime.strptime(d, "%d/%m/%Y").date() for d in schedule)
    month = datetime.strptime(period, "%B %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    if f"Index reference period: {BASE}." not in page:
        raise ValueError("Unknown index reference period")
    previous = month - timedelta(days=1)
    year_ago = month.replace(year=month.year - 1)
    changes = [f"{start:%b %Y} to {month:%b %Y}" for start in (previous, year_ago)]
    headline = table(page, "All groups CPI, index numbers and percentage changes",
                     [["", "Index number(a)", "Percentage change (%)"],
                      ["", month.strftime("%b-%y"), *changes]], AREAS)
    groups = table(page, "Group by capital city, annual percentage change", [["Group", *AREAS]], GROUPS)
    rows = []
    for i, area in enumerate(AREAS):
        index, monthly, annual = headline[i]
        by_group = {name: row[i] for name, row in zip(GROUPS, groups)}
        if (not re.fullmatch(r"[1-9]\d{0,3}\.\d{2}", index) or annual != by_group.pop("All groups")
                or not all(re.fullmatch(r"-?\d{1,3}\.\d", v) for v in [monthly, annual, *by_group.values()])):
            raise ValueError(f"Invalid or inconsistent CPI for {area}")
        rows.append(dict(area=area, all_groups_index=index, monthly_change_pct=monthly,
                         annual_change_pct=annual, annual_change_pct_by_group=by_group))
    return rows, dict(latest_data=month.strftime("%Y-%m"), released=released.isoformat(),
                      next_release=next_release.isoformat(), release_due=today >= next_release,
                      index_reference=BASE, monthly_period=changes[0], annual_period=changes[1])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--city", type=str.title, choices=CITIES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.city or args.city == r["area"]]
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
        code, message = 6, f"Cannot verify ABS CPI data: {exc}"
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
        print("ABS CPI | {latest_data} | released {released} | next release {next_release}".format(**info))
        if info["release_due"]:
            print("New release due. Current figures unknown.")
        print("{returned} of {total} areas including weighted average | index base {index_reference}".format(**info))
        print("Monthly {monthly_period} | annual {annual_period}".format(**info))
        for row in result["results"]:
            print("{area} | All groups {all_groups_index} | monthly {monthly_change_pct}% | "
                  "annual {annual_change_pct}%".format(**row))
            for group, value in row["annual_change_pct_by_group"].items():
                print(f"  {group} annual {value}%")
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
