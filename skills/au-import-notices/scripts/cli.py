#!/usr/bin/env python3
"""Look up DAFF import industry notices in a published annual index."""
import unicodedata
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
from source_markup import visible_html

HOST = "www.agriculture.gov.au"
BASE = "https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice"
PUBLISHER = "Department of Agriculture, Fisheries and Forestry"
LICENCE = "CC BY 4.0 for department material except where specified. Third-party rights may apply."
FIRST_YEAR = 2021


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def today():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def clean(value):
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def title_key(value):
    # Also match previously copied titles where a break before "(Updated ...)" was lost.
    return plain(value).replace(" (", "(")


def number_key(value):
    return re.sub(r"\s*[-‐‑‒–—―−]\s*", "-", value.strip())


def notice_link(cell, year, number):
    anchors = re.findall(r"<a\b[^>]*>", cell, re.I)
    if not anchors:
        return None, False
    expected = f"{BASE}/{year}/{number}"
    links = re.findall(r"""\shref\s*=\s*["']([^"']+)["']""", anchors[0], re.I)
    if len(anchors) == len(links) == 1:
        href = html.unescape(links[0]).strip().removesuffix("/")
        if href in (expected, expected.removeprefix(f"https://{HOST}"), expected.removeprefix("https:")):
            return expected, False
    return None, True


def parse(page, year, now):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    stamp = re.search(r'Page last updated:\s*</span>\s*<span[^>]*>\s*<time datetime="([^"]+)"', page)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if (not title or clean(title[1]) != f"Import industry advice notices {year}"
            or len(tables) != 1 or not stamp
            or re.search(r"""\brel\s*=\s*['"]?next\b|pager__item|>\s*Next\b""", page, re.I)):
        raise ValueError("Missing or unexpected annual notices page")
    updated = datetime.fromisoformat(stamp[1])
    january = year == now.year and now.month == 1
    if updated.tzinfo is None or updated.date() > now or (
            updated.year < year and not (january and (now - updated.date()).days <= 31)):
        raise ValueError("Invalid archive update date")
    table = tables[0]
    headers = re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (list(map(clean, headers)) != ["Date", "No.", "Description"] or "</tbody>" not in table
            or not rows or len(rows) != table.count("<tr")):
        raise ValueError("Incomplete or changed notices table")
    if len(rows) == 1:
        # A new annual index can be published before the first January notice.
        label = re.match(r"[^>]*>\s*([^<]+)</time>", page[stamp.end():])
        if (not january or not label or datetime.strptime(label[1].strip(), "%d %B %Y").date() != updated.date()
                or not re.fullmatch(r"\s*<thead>\s*<tr>.*?</tr>\s*</thead>\s*<tbody>\s*</tbody>\s*", table, re.S)
                or re.search(r"unavailable|unable to load|maintenance|access denied|<td\b|[?&]page=", page, re.I)):
            raise ValueError("Cannot verify a header-only annual notices table")
        return [], updated.isoformat(), None, [], [], []
    notices, numbers, skipped, invalid_links = [], set(), [], []
    for index, row in enumerate(rows[1:], 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        label = f"row {index}"
        try:
            if len(cells) != 3 or row.count("<td") != 3:
                raise ValueError("Incomplete notice row")
            date_text, printed_number, description = map(clean, cells)
            number = number_key(printed_number)
            if not re.fullmatch(r"[0-9]{1,4}-" + str(year), number):
                raise ValueError("Unexpected notice number")
            label = number
            seq = int(number.split("-")[0])
            if not seq or seq in numbers:
                raise ValueError("Invalid or duplicate notice number")
            if not description or "\ufffd" in description:
                raise ValueError("Missing or unreadable title")
            # Some annual tables print a day and month only, or omit the space before the year.
            date_value = re.sub(r"(?<=[A-Za-z]),?\s*(?=[0-9]{4}$)", " ", date_text)
            year_from_index = bool(re.fullmatch(r"[0-9]{1,2} [A-Za-z]+", date_value))
            if year_from_index:
                date_value += f" {year}"
            published = datetime.strptime(date_value, "%d %B %Y").date()
            if published > updated.date():
                raise ValueError("Dated after page update")
        except ValueError as exc:
            skipped.append(f"{label}: {exc}")
            continue
        numbers.add(seq)
        url, invalid = notice_link(cells[2], year, number)
        if invalid:
            invalid_links.append(number)
        notices.append({"number": number, "date": published.isoformat(), "title": description,
                        "printed_date": date_text, "year_from_index": year_from_index,
                        "url": url, "date_year_mismatch": published.year != year})
    if not notices:
        raise ValueError("No readable notices in annual table")
    latest = max((n["date"] for n in notices if not n["date_year_mismatch"]), default=None)
    if latest is None:
        raise ValueError("No verifiable notices for selected year")
    gaps = sorted(set(range(1, max(numbers) + 1)) - numbers)
    return notices, updated.isoformat(), latest, gaps, skipped, invalid_links


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=10, max_bytes=1_000_000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def lookup(args, year, now):
    url = f"{BASE}/{year}"
    try:
        page = fetch_text(url)
    except nzfetch.UnexpectedReply as exc:
        if (getattr(exc, "status", None) != 404 or year != now.year or now.month != 1
                or year <= 2025 or args.number or getattr(args, "year", None) is not None):
            raise
        data = lookup(args, year - 1, now)
        data["meta"].update(partial=True, requested_year=year,
                            coverage=f"{year} index unavailable (404). Showing {year - 1} only.")
        return data
    notices, updated, latest, gaps, skipped, invalid_links = parse(page, year, now)
    query = title_key(args.search or "")
    matches = [r for r in notices if query in title_key(r["title"])
               and (args.number is None or r["number"].lstrip("0") == args.number.lstrip("0"))]
    if matches and args.offset >= len(matches):
        raise InvalidInput("Offset outside matching results")
    results = matches[args.offset:args.offset + args.limit]
    end = min(args.offset + len(results), len(matches))
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest)
    meta.update(archive_year=year, page_updated=updated, listed=len(notices) + len(skipped), total=len(matches),
                skipped=skipped, skipped_count=len(skipped), invalid_links=invalid_links,
                returned=len(results), offset=args.offset, next_offset=end if end < len(matches) else None,
                paging_complete=end == len(matches), missing_sequence_numbers=gaps,
                partial=bool(gaps or skipped or invalid_links) or end < len(matches) or args.offset > 0,
                date_conflicts=[r["number"] for r in notices if r["date_year_mismatch"]],
                unlinked=[r["number"] for r in notices if r["url"] is None],
                coverage="Annual index in source order only. Publication dates do not establish current rules.")
    if latest and year == now.year and (now - datetime.fromisoformat(latest).date()).days > 31:
        meta["coverage"] += " Latest listing over 31 days old. Current coverage unknown."
    if not notices:
        if args.offset:
            raise InvalidInput("Offset outside empty index")
        meta["coverage"] += " No notices listed. Current import requirements unknown."
        return result_envelope([], meta)
    if not matches and skipped:
        return error_envelope(6, f"No verified match in partial {year} table", meta)
    if not matches:
        return error_envelope(2, f"No match among readable entries in the {year} index", meta)
    return result_envelope(results, meta)


def display(data):
    m = data["meta"]
    print(f"{PUBLISHER} | import notices {m['archive_year']} | {m['page_updated']}")
    print(f"{m['source_url']} | retrieved {m['retrieved_at']} | {LICENCE}")
    print(f"{m['returned']} of {m['total']} matches from offset {m['offset']} | {m['listed']} listed")
    print(m["coverage"])
    if m["partial"]:
        print("Partial results")
    for key in ("missing_sequence_numbers", "date_conflicts", "unlinked", "invalid_links", "skipped"):
        if m[key]:
            print(f"{key.replace('_', ' ').capitalize()}: {', '.join(map(str, m[key]))}")
    for row in data["results"]:
        warning = " (year conflict)" if row["date_year_mismatch"] else ""
        if row["year_from_index"]:
            warning = " (year from index)"
        print(f"{row['date']}{warning} | {row['number']} | {row['title']}")
        print("  " + (row["url"] or "No verified link in index"))
    print("Last page" if m["paging_complete"] else f"Next: --offset {m['next_offset']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help=f"archive year from {FIRST_YEAR} (default current Canberra year)")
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
            args.number = number_key(args.number)
            if not re.fullmatch(r"[0-9]{1,4}-[0-9]{4}", args.number):
                raise InvalidInput("Use the full notice number including year")
            number_year = int(args.number[-4:])
            if year is not None and year != number_year:
                raise InvalidInput("Notice number and year disagree")
            year = number_year
        year = now.year if year is None else year
        if not FIRST_YEAR <= year <= now.year:
            raise InvalidInput(f"Select an archive from {FIRST_YEAR} to {now.year}")
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise InvalidInput("Limit must be 1–100 and offset non-negative")
        if args.search is not None and not plain(args.search):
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
    elif "error" in data:
        print(data["error"]["message"], data["meta"]["coverage"], file=sys.stderr)
        if data["meta"]["skipped"]:
            print("Skipped", data["meta"]["skipped_count"], data["meta"]["skipped"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
