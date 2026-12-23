#!/usr/bin/env python3
"""Search the Australian Treasury FOI disclosure log."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from collections import Counter
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://treasury.gov.au"
INDEX = ROOT + "/the-department/accountability-reporting/foi-disclosure-log"
OWNER = "Australian Government Treasury"
TERMS = "© Commonwealth of Australia, CC BY 4.0 with exceptions"
COLUMNS = ["Title", "FOI number", "Release date"]
PATH = r"/(?:(?:the-department/accountability-reporting/)?foi(?:-disclosure-log)?/[\w.-]+|\d+)"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def parse_row(row):
    cells = re.findall(r'<td headers="([^"]+)"[^>]*>(.*?)</td>', row, re.S)
    if row.count("<td") != 3 or [key for key, _ in cells] != [
            "view-title-table-column", "view-field-foi-number-table-column", "view-field-date-table-column"]:
        raise ValueError("Missing or changed disclosure cells")
    link = re.fullmatch(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', cells[0][1].strip())
    number = clean(cells[1][1]) or None
    stamp = re.fullmatch(r'<time datetime="([^"]+)"[^>]*>([^<]+)</time>', cells[2][1].strip())
    if (not link or not clean(link[2]) or not re.fullmatch(PATH, link[1])
            or link[1].split("/")[-1] in (".", "..") or "<" in (number or "") or not stamp):
        raise ValueError("Invalid disclosure title, reference, link or date")
    released = datetime.strptime(clean(stamp[2]), "%d %B %Y").date()
    if not stamp[1].endswith("Z") or released != datetime.fromisoformat(stamp[1][:-1] + "+00:00").date():
        raise ValueError("Printed and machine-readable release dates disagree")
    return dict(title=clean(link[2]), foi_number=number, released=released.isoformat(), url=ROOT + link[1])


def parse_log(text):
    if ('</html>' not in text or 'FOI Disclosure Log' not in text or '\ufffd' in text
            or re.search(r'rel=["\']next["\']|class="[^"]*\bpager\b', text)):
        raise ValueError("Unexpected, paginated or incomplete Treasury log")
    tables = re.findall(r'<table\b[^>]*>(.*?)</table>', text, re.S)
    if len(tables) != 1 or text.count("<table") != 1:
        raise ValueError("Expected one disclosure table")
    table = tables[0]
    headings = [clean(h) for h in re.findall(r'<th\s[^>]*>([^<]+)</th>', table)]
    if headings != COLUMNS or table.count("<tbody>") != 1 or table.count("</tbody>") != 1:
        raise ValueError("Unexpected disclosure table headings or body")
    body = table.split("<tbody>")[1].split("</tbody>")[0]
    records = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not records or re.sub(r"<tr>.*?</tr>", "", body, flags=re.S).strip() or table.count("<td") != 3 * len(records):
        raise ValueError("No releases or incomplete disclosure rows")
    rows = [parse_row(record) for record in records]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate disclosure link")
    counts = Counter(r["foi_number"] for r in rows)
    for row in rows:
        number = row["foi_number"]
        suffix = row["url"].split("/")[-1]
        issues = []
        if not number:
            issues.append("No FOI number printed")
        elif counts[number] > 1:
            issues.append("Multiple releases share this printed FOI number")
        if number and number.isdigit() and suffix.isdigit() and number != suffix:
            issues.append("Printed FOI number differs from link suffix")
        if issues:
            row["warnings"] = issues
    if not any(r["released"] == "2012-06-27" for r in rows):
        raise ValueError("Historical releases missing. Check Treasury log coverage.")
    return rows


def run(argv):
    parser = Parser(description=__doc__)
    command = parser.add_subparsers(required=True).add_parser("search")
    command.add_argument("title", nargs="?", help="title substring")
    command.add_argument("--number", help="substring of the printed FOI number field")
    command.add_argument("--year", type=int, help="release year")
    command.add_argument("--limit", type=int, default=10)
    command.add_argument("--offset", type=int, default=0)
    command.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise InputError("Use --limit 1–100 and a nonnegative --offset")
        if any(s is not None and not s.strip() for s in (args.title, args.number)):
            raise InputError("Title and reference filters cannot be blank")
        # Allow releases up to the latest possible Australian eastern calendar date.
        today = (datetime.now(timezone.utc) + timedelta(hours=11)).date()
        if args.year is not None and not 1000 <= args.year <= today.year:
            raise InputError("Use a four-digit release year up to this year")
        text = nzfetch.fetch_text(INDEX, allowed_hosts={"treasury.gov.au"}, timeout=15, max_bytes=2_000_000)
        rows = parse_log(text)
        newest = max(row["released"] for row in rows)
        age = (today - datetime.strptime(newest, "%Y-%m-%d").date()).days
        if age < 0:
            raise ValueError("Future release in Treasury log")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(INDEX, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    title = (args.title or "").strip().casefold()
    number = (args.number or "").strip().casefold()
    matches = [r for r in rows if title in r["title"].casefold()
               and number in (r["foi_number"] or "").casefold()
               and (args.year is None or r["released"].startswith(str(args.year)))]
    results = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(results)
    meta = provenance(INDEX, OWNER, licence=TERMS, latest_data=newest)
    meta.update(total=len(rows), matched=len(matches), returned=len(results), offset=args.offset,
                next_offset=end if end < len(matches) else None, paging_complete=True,
                missing_numbers=sum(r["foi_number"] is None for r in rows))
    warnings = []
    if age > 90:
        warnings.append("Latest disclosure over 90 days old. Freshness unknown.")
    if not matches:
        warnings.append("No matching entry in this published log.")
    elif not results:
        warnings.append("Offset past last matching disclosure.")
    if args.number:
        warnings.append("Number search uses printed text only. Ranges are not expanded. Some entries lack numbers.")
    if warnings:
        meta["warnings"] = warnings
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['returned']} shown, {meta['matched']} matched in {meta['total']} releases, "
              f"{meta['missing_numbers']} without numbers. Latest release {meta['latest_data']}.")
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['released']} | {row['foi_number'] or 'unknown'} | {row['title']}\n{row['url']}")
            for warning in row.get("warnings", []):
                print(warning)
        if meta["next_offset"] is not None:
            print("Continue with --offset", meta["next_offset"])
        print(f"{TERMS} | {INDEX} | retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
