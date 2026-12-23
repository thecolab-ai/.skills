#!/usr/bin/env python3
"""Read one complete annual Victorian government school term table."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.vic.gov.au/school-term-dates-and-holidays-victoria"
PUBLISHER = "State Government of Victoria"
LICENCE = "CC BY 4.0, © Copyright State Government of Victoria"
ZONE = "Australia/Melbourne"


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def calendar_date(year, text):
    day = datetime.strptime(f"{text} {year}", "%A %d %B %Y").date()
    if day.strftime("%A") != text.split()[0]:
        raise ValueError(f"weekday mismatch for {text} {year}")
    return day.isoformat()


def parse_calendar(html, year):
    updated = re.findall(r'data-cy="updated-date"[^>]*>\s*Updated\s*<time datetime="([^"]+)"', html)
    if len(updated) != 1:
        raise ValueError("missing or ambiguous calendar update time")
    stamp = datetime.fromisoformat(updated[0].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("invalid calendar update time")

    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", html, re.S)
    matches = {}
    for table in tables:
        caption = re.search(r"<caption>([0-9]{4}) Victorian school term dates</caption>", table)
        if caption:
            key = int(caption[1])
            if key in matches or table.count("<caption>") != 1:
                raise ValueError("ambiguous annual table")
            matches[key] = table
    if not matches or len(matches) != len(tables):
        raise ValueError("missing or unrecognised term tables")
    if year not in matches:
        raise InvalidInput(f"No table for {year}. Published years {sorted(matches)}")
    table = matches[year]
    headers = re.findall(r"<th\b[^>]*>([^<]*)</th>", table)
    if headers != ["Term", "Start date", "Finish date"]:
        raise ValueError("unexpected term headings")
    body = re.search(r"<tbody>(.*?)</tbody>", table, re.S)
    if not body or table.count("<tr>") != 5:
        raise ValueError("incomplete annual calendar")
    rows = re.findall(r"<tr>(.*?)</tr>", body[1], re.S)
    if len(rows) != 4:
        raise ValueError("expected four terms")

    terms = []
    for number, row in enumerate(rows, 1):
        cells = re.fullmatch(rf"\s*<td>Term {number}</td>\s*<td>([^<]+)</td>\s*<td>([^<]+)</td>\s*", row)
        if not cells:
            raise ValueError(f"unexpected Term {number} row")
        start, finish = cells.groups()
        term = {"term": number}
        if number == 1:
            dates = re.fullmatch(r"(.+) \(students start (.+) in government schools\)", start)
            if not dates:
                raise ValueError("missing Term 1 student start")
            start = dates[1]
            term["student_start"] = calendar_date(year, dates[2])
        term["start"] = calendar_date(year, start)
        term["finish"] = calendar_date(year, finish)
        if not term["start"] <= term.get("student_start", term["start"]) < term["finish"]:
            raise ValueError("invalid term date order")
        if terms and terms[-1]["finish"] >= term["start"]:
            raise ValueError("overlapping school terms")
        terms.append(term)
    return terms, updated[0]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int, help="published calendar year, e.g. 2027")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if not 1000 <= args.year <= 9999:
            raise InvalidInput("expected a four-digit year")
        html = nzfetch.fetch_text(URL, allowed_hosts={"www.vic.gov.au"}, timeout=10,
                                  max_bytes=2_000_000, accept="text/html")
        rows, updated = parse_calendar(html, args.year)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid school calendar: {exc}", meta)
    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=updated)
    meta.update(time_zone=ZONE, total=len(rows), complete=True)
    return result_envelope(rows, meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Victorian government schools ({ZONE}) · all {meta['total']} terms")
        for term in data["results"]:
            note = f" (students start {term['student_start']})" if "student_start" in term else ""
            print(f"Term {term['term']}   {term['start']} to {term['finish']}{note}")
        print(f"Updated {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(LICENCE, URL, sep="\n")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
