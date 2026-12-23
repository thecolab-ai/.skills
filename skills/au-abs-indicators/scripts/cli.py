#!/usr/bin/env python3
"""Read the ABS Key economic indicators snapshot, preserving published labels."""
import argparse
import calendar
import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.abs.gov.au"
URL = "https://www.abs.gov.au/statistics/economy/key-indicators"
PUBLISHER = "Australian Bureau of Statistics"
LICENCE = "CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer"
COLUMNS = ["Indicator", "Period", "Unit", "Value", "Change previous period",
           "Change same period last year"]
# Reject a shortened snapshot even when the remaining tables parse cleanly.
EXPECTED = {"National accounts": 1, "International accounts": 8,
            "Consumption and investment": 3, "Production": 6, "Prices": 5,
            "Labour force and demography": 7, "Incomes": 2, "Lending indicators": 6}
UNITS = {"$m", "$b", "$", "%", "no.", "Index no.", "Index No.", "'000"}
NUMBER = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
CAUTION = ("Snapshot only. Later figures may exist. "
           "Check linked releases for updates and any unlabelled change units.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def contents(fragment, tag):
    blocks = re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", fragment, re.S | re.I)
    if len(blocks) != len(re.findall(fr"<{tag}\b", fragment, re.I)):
        raise ValueError(f"Incomplete {tag} in ABS page")
    return blocks


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", fragment)).split())


def period_end(period):
    match = re.fullmatch(r"([a-z]+)( qtr)? (\d{4})", period, re.I)
    if not match:
        raise ValueError(f"Unknown ABS period {period}")
    name, quarter, year = match.groups()
    month = next((i for i in range(1, 13) if name.title() in
                  (calendar.month_name[i], calendar.month_abbr[i], "Sept" if i == 9 else "")), None)
    if not month or (quarter and month % 3):
        raise ValueError(f"Unknown ABS month or quarter {period}")
    return date(int(year), month, calendar.monthrange(int(year), month)[1])


def parse_row(row, topic, today):
    cells = contents(row, "td")
    if len(cells) != 6:
        raise ValueError(f"Expected six cells in {topic}")
    indicator, period, unit, value, previous, annual = map(clean, cells)
    links = re.findall(r'<a\b[^>]*\bhref="(/statistics/[\w/-]+)"', cells[0])
    if len(links) != 1 or not indicator or unit not in UNITS or not re.fullmatch(NUMBER, value):
        raise ValueError(f"Invalid indicator, link, value or unit in {topic}")
    for change in (previous, annual):
        if not re.fullmatch(fr"{NUMBER}(?:%| pts)?|na|np|\.\s*\.", change, re.I):
            raise ValueError(f"Unknown change for {indicator}")
    end = period_end(period)
    if end > today:
        raise ValueError(f"Future ABS period {period}")
    result = dict(topic=topic, indicator=indicator, period=period, unit=unit, value=value,
                  change_previous_period=previous, change_same_period_last_year=annual,
                  release_url=f"https://{HOST}{links[0]}")
    if (today - end).days > 100:
        result["warning"] = "Older observation (period ended over 100 days ago). Check release."
    return result


def parse_page(page, today):
    records = []
    counts = {}
    seen = set()
    for table in contents(page, "table"):
        captions = contents(table, "caption")
        if len(captions) != 1:
            raise ValueError("Missing or repeated table caption")
        topic = clean(captions[0])
        rows = contents(table, "tr")
        if topic in counts or not rows or list(map(clean, contents(rows[0], "th"))) != COLUMNS:
            raise ValueError(f"Unexpected ABS table or columns for {topic}")
        counts[topic] = len(rows) - 1
        for row in rows[1:]:
            record = parse_row(row, topic, today)
            if record["indicator"] in seen:
                raise ValueError("Duplicate indicator in ABS page")
            seen.add(record["indicator"])
            records.append(record)
    if counts != EXPECTED:
        raise ValueError("ABS snapshot incomplete or coverage changed (expected eight tables, 38 rows)")
    if (today - max(period_end(r["period"]) for r in records)).days > 100:
        raise ValueError("Stale ABS snapshot, no recent observations")
    return records


def meta():
    return provenance(URL, PUBLISHER, licence=LICENCE)


def lookup(argv):
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True).add_parser("indicators", help="read the national snapshot")
    cmd.add_argument("--match", help="case-insensitive substring in indicator or topic, e.g. unemployment")
    cmd.add_argument("--json", action="store_true", help="machine-readable output")
    try:
        args = parser.parse_args(argv)
        term = args.match.strip().casefold() if args.match is not None else ""
        if args.match is not None and not term:
            raise InputError("Supply a non-empty --match")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=10, max_bytes=1_000_000)
        records = parse_page(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        term = {"cpi": "consumer price index", "wpi": "wage price index"}.get(term, term)
        selected = [r for r in records if term in r["indicator"].casefold() or term in r["topic"].casefold()]
        if not selected:
            raise InputError("No matching ABS indicator or topic. Omit --match to list all.")
        latest = max((r["period"] for r in selected), key=period_end)
        info = dict(meta(), latest_data=latest, total=len(selected), snapshot_total=len(records),
                    complete=True, note=CAUTION)
        return result_envelope(selected, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone data unavailable", meta())
    except ValueError as exc:
        return error_envelope(6, str(exc), meta())


def main(argv):
    payload = lookup(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        info = payload["meta"]
        print(f"{PUBLISHER} | {URL} | retrieved {info['retrieved_at']}")
        print(f"All {info['total']} matches from {info['snapshot_total']} indicators. {CAUTION}")
        for row in payload["results"]:
            print("{topic} | {indicator} | {period} | {value} {unit}\n"
                  "  Change from previous period {change_previous_period}, "
                  "from a year earlier {change_same_period_last_year}\n  {release_url}".format(**row))
            if "warning" in row:
                print(" ", row["warning"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
