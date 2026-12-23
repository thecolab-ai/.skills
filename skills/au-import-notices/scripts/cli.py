#!/usr/bin/env python3
"""Look up DAFF import industry notices in a published annual index."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.agriculture.gov.au"
BASE = "https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice"
PUBLISHER = "Department of Agriculture, Fisheries and Forestry"
LICENCE = "CC BY 4.0 for department material except where specified. Third-party rights may apply."


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def today():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def parse(page, year, now):
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    stamp = re.search(r'Page last updated:\s*</span>\s*<span[^>]*>\s*<time datetime="([^"]+)"', page)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if (not title or clean(title[1]) != f"Import industry advice notices {year}"
            or len(tables) != 1 or not stamp or 'rel="next"' in page):
        raise ValueError("Missing or unexpected annual notices page")
    updated = datetime.fromisoformat(stamp[1])
    if updated.tzinfo is None or updated.date() > now or updated.year < year:
        raise ValueError("Invalid archive update date")
    table = tables[0]
    headers = re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (list(map(clean, headers)) != ["Date", "No.", "Description"] or "</tbody>" not in table
            or len(rows) < 2 or len(rows) != table.count("<tr")):
        raise ValueError("Empty, incomplete or changed notices table")
    notices, numbers = [], set()
    for row in rows[1:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 3 or row.count("<td") != 3:
            raise ValueError("Incomplete notice row")
        date_text, number, description = map(clean, cells)
        if not description or not re.fullmatch(r"[0-9]{1,4}-" + str(year), number):
            raise ValueError("Missing title or unexpected notice number")
        seq = int(number.split("-")[0])
        if not seq or seq in numbers:
            raise ValueError("Invalid or duplicate notice number")
        numbers.add(seq)
        published = datetime.strptime(date_text, "%d %B %Y").date()
        if published > updated.date():
            raise ValueError(f"{number} dated after page update")
        links = re.findall(r'href="([^"]+)"', cells[2])
        if links and links != [f"/biosecurity-trade/import/industry-advice/{year}/{number}"]:
            raise ValueError(f"Unexpected link for {number}")
        if not links and "<a" in cells[2]:
            raise ValueError("Unexpected notice link format")
        notices.append({"number": number, "date": published.isoformat(), "title": description,
                        "url": "https://" + HOST + links[0] if links else None,
                        "date_year_mismatch": published.year != year})
    if 1 not in numbers:
        raise ValueError("Missing first notice of the year")
    latest = max(n["date"] for n in notices)
    if latest[:4] != str(year):
        raise ValueError("No verifiable notices for selected year")
    if year == now.year and (now - datetime.fromisoformat(latest).date()).days > 31:
        raise ValueError(f"Current index may be stale. Latest listed notice: {latest}")
    gaps = sorted(set(range(1, max(numbers) + 1)) - numbers)
    return notices, updated.isoformat(), latest, gaps


def lookup(args, year, now):
    url = f"{BASE}/{year}"
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=10, max_bytes=1_000_000)
    notices, updated, latest, gaps = parse(page, year, now)
    query = (args.search or "").casefold().strip()
    matches = [r for r in notices if query in r["title"].casefold()
               and (args.number is None or r["number"] == args.number)]
    if not matches:
        raise InvalidInput("No matching entry in this year's published index")
    if args.offset >= len(matches):
        raise InvalidInput("Offset outside matching results")
    results = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(results)
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest)
    meta.update(archive_year=year, page_updated=updated, listed=len(notices), total=len(matches),
                returned=len(results), offset=args.offset, next_offset=end if end < len(matches) else None,
                paging_complete=end == len(matches), missing_sequence_numbers=gaps,
                partial=bool(gaps) or end < len(matches) or args.offset > 0,
                date_conflicts=[r["number"] for r in notices if r["date_year_mismatch"]],
                unlinked=[r["number"] for r in notices if r["url"] is None],
                coverage="Annual index in source order only. Publication dates do not establish current rules.")
    return result_envelope(results, meta)


def display(data):
    m = data["meta"]
    print(f"{PUBLISHER} | import notices {m['archive_year']} | {m['page_updated']}")
    print(f"{m['source_url']} | retrieved {m['retrieved_at']} | {LICENCE}")
    print(f"{m['returned']} of {m['total']} matches from offset {m['offset']} | {m['listed']} listed")
    print(m["coverage"])
    for key in ("missing_sequence_numbers", "date_conflicts", "unlinked"):
        if m[key]:
            print(f"{key.replace('_', ' ').capitalize()}: {', '.join(map(str, m[key]))}")
    for row in data["results"]:
        warning = " (year conflict)" if row["date_year_mismatch"] else ""
        print(f"{row['date']}{warning} | {row['number']} | {row['title']}")
        print("  " + (row["url"] or "No link published in index"))
    print("Last page" if m["paging_complete"] else f"Next: --offset {m['next_offset']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="archive year from 2025 (default current Canberra year)")
    parser.add_argument("--number", help="exact notice ID including year, e.g. 151-2026")
    parser.add_argument("--search", help="substring of the notice title")
    parser.add_argument("--limit", type=int, default=20, help="1–100 entries")
    parser.add_argument("--offset", type=int, default=0, help="matches to skip")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        now = today()
        year = args.year
        if args.number is not None:
            if not re.fullmatch(r"[0-9]{1,4}-[0-9]{4}", args.number):
                raise InvalidInput("Use the full notice number including year")
            number_year = int(args.number[-4:])
            if year is not None and year != number_year:
                raise InvalidInput("Notice number and year disagree")
            year = number_year
        year = now.year if year is None else year
        if not 2025 <= year <= now.year:
            raise InvalidInput(f"Select an archive from 2025 to {now.year}")
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise InvalidInput("Limit must be 1–100 and offset non-negative")
        if args.search is not None and not args.search.strip():
            raise InvalidInput("Supply a non-empty search string")
        url = f"{BASE}/{year}"
        data = lookup(args, year, now)
    except (ValueError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        else:
            code = 2 if isinstance(exc, InvalidInput) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
