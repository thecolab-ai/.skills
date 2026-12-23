#!/usr/bin/env python3
"""Read the current ABARES weekly commodity price table."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.agriculture.gov.au/abares/data/weekly-commodity-price-update"
ATTRIBUTION = "https://www.agriculture.gov.au/abares/products/weekly_update/data-attribution"
PUBLISHER = "Department of Agriculture, Fisheries and Forestry"
LICENCE = "CC BY 4.0 for department material except where specified. Third-party rights may apply."
HEADINGS = ["Indicator", "Week average", "Unit", "Latest Price", "Previous Week",
            "Weekly change", "Price 12 months ago", "Annual change"]
GROUPS = {
    "Selected world indicator prices": "world",
    "Selected Australian grain export prices": "grain",
    "Selected domestic livestock indicator prices": "livestock",
    "Global Dairy Trade (GDT) weighted average prices a": "dairy",
}
MINIMUM = {"world": 8, "grain": 5, "livestock": 5, "dairy": 4}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", cell)).split())


def number(value, suffix=""):
    if not re.fullmatch(r"-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?" + suffix, value):
        raise ValueError(f"Unexpected price or percentage: {value!r}")
    value = value.removesuffix(suffix).replace(",", "")
    return float(value) if "." in value else int(value)


def parse_indicator(cells, group, issue, today):
    label, week, unit, price, previous, weekly, year_ago, annual = cells
    if not label or unit not in {"A$/US$", "US$/t", "USc/lb", "Ac/kg clean",
                                  "A$/t", "Ac/kg cwt", "Ac/kg lwt"}:
        raise ValueError("Missing indicator or unexpected price unit")
    # Week average is published without a year. Resolve only for age checks.
    year = issue.year
    if issue.month == 1 and week.endswith("-Dec"):
        year -= 1
    observation = datetime.strptime(f"{week}-{year}", "%d-%b-%Y").date()
    if observation > issue:
        raise ValueError(f"Week average after publication for {label}")
    return {
        "group": group, "indicator": label, "week_average": week, "unit": unit,
        "stale": (today - observation).days > (24 if group == "dairy" else 10),
        "latest_price": number(price), "previous_week": number(previous),
        "weekly_change_percent": number(weekly, "%"), "price_12_months_ago": number(year_ago),
        "annual_change_percent": number(annual, "%"),
    }


def parse(page, today):
    sections = re.findall(r"<h3[^>]*>Current indicators\s*[–-]\s*([^<]+)</h3>\s*"
                          r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if len(sections) != 1 or 'rel="next"' in page:
        raise ValueError("Expected one complete current indicators table")
    stamp, table = sections[0]
    issue = datetime.strptime(stamp.strip(), "%d %B %Y").date()
    if not timedelta() <= today - issue <= timedelta(days=10):
        raise ValueError(f"Stale or future weekly update: {issue}")
    headers = re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)
    if list(map(clean, headers)) != HEADINGS or "</tbody>" not in table:
        raise ValueError("Price columns changed or incomplete table")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    results, counts, seen = [], {}, set()
    group = None
    for row in rows[1:]:
        cells = list(map(clean, re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)))
        if len(cells) == 1 and cells[0] in GROUPS and 'colspan="8"' in row:
            group = GROUPS[cells[0]]
            if group in counts:
                raise ValueError("Duplicate group")
            counts[group] = 0
            continue
        if not group or len(cells) != 8 or row.count("<td") != 8 or cells[0] in seen:
            raise ValueError("Unexpected or duplicate indicator row")
        results.append(parse_indicator(cells, group, issue, today))
        counts[group] += 1
        seen.add(cells[0])
    if table.count("<tr") != len(rows) or any(counts.get(g, 0) < n for g, n in MINIMUM.items()):
        raise ValueError("Incomplete price table")
    return issue.isoformat(), results


def local_date():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def lookup(group=None, indicator=None):
    if indicator is not None and not indicator.strip():
        raise InputError("Supply a non-empty indicator")
    page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.agriculture.gov.au"},
                              timeout=10, max_bytes=500_000)
    issue, rows = parse(page, local_date())
    query = (indicator or "").strip().casefold()
    results = [r for r in rows if (not group or r["group"] == group)
               and query in r["indicator"].casefold()]
    if not results:
        raise InputError("No matching indicator. Run prices without filters for the list.")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=issue)
    meta.update(total_indicators=len(rows), returned=len(results), paging_complete=True,
                attribution_url=ATTRIBUTION, publication="ABARES Weekly commodity price update",
                note="Week average dates vary. Global Dairy Trade updates twice monthly.")
    return result_envelope(results, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | {meta['publication']} | {meta['latest_data']}")
    print(f"{SOURCE_URL} | retrieved {meta['retrieved_at']}")
    print(f"{meta['returned']}/{meta['total_indicators']} indicators | complete table")
    print(meta["note"])
    for row in payload["results"]:
        flag = "STALE " if row["stale"] else ""
        print(f"{flag}{row['indicator']} ({row['group']}, {row['week_average']})")
        print(f"  {row['latest_price']} {row['unit']} | previous week {row['previous_week']} "
              f"({row['weekly_change_percent']:+}%) | 12 months ago {row['price_12_months_ago']} "
              f"({row['annual_change_percent']:+}%)")
    print(f"{LICENCE} {ATTRIBUTION}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    prices = parser.add_subparsers(required=True).add_parser("prices", help="weekly price indicators")
    prices.add_argument("--group", choices=list(GROUPS.values()))
    prices.add_argument("--indicator", help="case-insensitive substring in the indicator label")
    prices.add_argument("--json", action="store_true", help="emit JSON")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.group, args.indicator)
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        else:
            code = 2 if isinstance(exc, InputError) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"ABARES: {message}", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
