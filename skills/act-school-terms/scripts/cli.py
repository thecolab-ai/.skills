#!/usr/bin/env python3
"""Read the ACT Government public school term calendar for 2026–30."""
import argparse
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.act.gov.au"
URL = "https://www.act.gov.au/__data/assets/word_doc/0006/2827590/ACT-public-school-term-dates-2026-30-web-print-friendly.docx"
GUIDE = "https://www.act.gov.au/living-in-the-act/public-holidays-school-terms-and-daylight-saving"
LICENCE = "© Australian Capital Territory. Reformatted under Creative Commons Attribution 4.0."
NOTICE = ("ACT public schools only. New students include Kindergarten, Year 7 and Year 11 even at the same "
          "school, and anyone starting at that school for the first time. Individual arrival times, exam "
          "periods and school changes unknown. File modification time is document metadata only.")
YEARS = ("2026", "2027", "2028", "2029", "2030")
DAY = r"(\w+ \d{1,2} \w+)"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_date(value, year):
    day = datetime.strptime(f"{value} {year}", "%A %d %B %Y").date()
    if day.strftime("%A") != value.split()[0]:
        raise ValueError("Weekday and date disagree")
    return day.isoformat()


def term_dates(value, year, term):
    opening = (rf"New students start school on {DAY}\.Continuing students return to school (?:on )?{DAY}\."
               if term == 1 else rf"Students start school on {DAY}\.")
    pattern = (rf"Teachers commence on {DAY} \(student-free day\)\." + opening
               + rf"Term {term} ends on {DAY}(?: {year})?\.")
    match = re.fullmatch(pattern, value)
    if not match:
        raise ValueError(f"Changed wording or dates for term {term} of {year}")
    days = [parse_date(group, year) for group in match.groups()]
    if days != sorted(set(days)):
        raise ValueError("Invalid date order")
    return dict(year=int(year), term=term, teachers_start_student_free=days[0],
                new_students_start=days[1], continuing_students_start=days[-2], term_end=days[-1])


def text(cell):
    return "".join(node.text or "" for node in cell.findall(".//{*}t")).strip()


def parse(raw, now, warnings=None):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(item.file_size for item in archive.infolist()) > 5_000_000:
            raise ValueError("Oversized term calendar")
        root = ET.fromstring(archive.read("word/document.xml"))
        properties = ET.fromstring(archive.read("docProps/core.xml"))
    modified, = properties.findall("{*}modified")
    stamp = datetime.strptime(modified.text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if stamp > now + timedelta(minutes=2) or stamp.year < 2024:
        raise ValueError("Unexpected document modification date")
    titles = [text(p) for p in root.findall("{*}body/{*}p") if text(p)]
    table, = root.findall(".//{*}tbl")
    headers, *rows = [[text(c) for c in tr.findall("{*}tc")] for tr in table.findall("{*}tr")]
    if (titles != ["ACT public school term dates 2026–30"] or headers != ["Year", "Term 1", "Term 2", "Term 3", "Term 4"]
            or any(len(row) != 5 for row in rows) or tuple(row[0] for row in rows) != YEARS):
        raise ValueError("Unexpected calendar title, years or terms")
    result = []
    for year, *cells in rows:
        for term, value in enumerate(cells, 1):
            try:
                row = term_dates(value, year, term)
            except ValueError:
                if warnings is None:
                    raise
                warnings.append(f"Skipped {year} term {term}: unverified wording, weekday or dates")
                continue
            if result and result[-1]["term_end"] >= row["teachers_start_student_free"]:
                raise ValueError("Overlapping terms")
            result.append(row)
    return modified.text, result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", choices=YEARS)
    parser.add_argument("--term", choices=("1", "2", "3", "4"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "ACT Government", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        data, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=20, max_bytes=500_000)
        target = urlsplit(final)
        if (target.scheme != "https" or target.hostname != HOST or target.query
                or unquote(target.path).rstrip("/") != urlsplit(URL).path):
            raise ValueError("Calendar moved")
        now = datetime.now(timezone.utc)
        warnings = []
        modified, rows = parse(data, now, warnings)
        selected = [r for r in rows if str(r["year"]) == args.year and (not args.term or str(r["term"]) == args.term)]
        if not selected:
            raise ValueError("No verifiable matching term. " + " ".join(warnings))
        meta.update(latest_data=modified, retrieved_at=now.isoformat().replace("+00:00", "Z"),
                    calendar_terms=len(rows) + len(warnings), matched=len(selected), paging_complete=True,
                    timezone="Australia/Sydney", notice=NOTICE, guidance_url=GUIDE)
        result = result_envelope(selected, meta)
        if warnings:
            result["warnings"] = warnings
            meta.update(partial=True, skipped=len(warnings))
        return result
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ET.ParseError, OSError, RuntimeError, zipfile.BadZipFile, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify term calendar: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{LICENCE}\n{URL}\nFile modified {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{NOTICE}\n{GUIDE}\n{meta['matched']} of {meta['calendar_terms']} terms · {meta['timezone']}")
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"Term {row['term']} · teachers start (student-free) {row['teachers_start_student_free']} · "
                  f"new students {row['new_students_start']} · continuing students {row['continuing_students_start']} "
                  f"· term ends {row['term_end']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
