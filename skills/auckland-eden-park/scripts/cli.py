#!/usr/bin/env python3
"""Read Eden Park's upcoming events grid in Auckland, New Zealand."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

URL = "https://edenpark.co.nz/events/"
HOST = "edenpark.co.nz"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def dates(label):
    parts = re.split(r"\s+[–-]\s+", label)
    if len(parts) > 2:
        raise ValueError(f"Unknown date format: {label}")
    end = parts[-1].split()
    start = parts[0].split()
    # Saturday 13 – Sunday 14 February 2027
    if len(start) in (2, 3):
        start += end[len(start):]

    def day(words):
        parsed = datetime.strptime(" ".join(words), "%A %d %B %Y").date()
        if parsed.strftime("%A") != words[0]:
            raise ValueError(f"Inconsistent weekday: {label}")
        return parsed

    first, last = day(start), day(end)
    if last < first:
        raise ValueError(f"Reversed date range: {label}")
    return first.isoformat(), last.isoformat()


def field(card, selector):
    nodes = card.findall(selector)
    if len(nodes) != 1 or not (value := " ".join("".join(nodes[0].itertext()).split())):
        raise ValueError(f"Expected one non-empty {selector} per event")
    return value


def parse_calendar(page):
    # The single custom grid ends immediately before the wrapper close and footer.
    pieces = re.split(r'(?=<div class="upcoming-events-grid\b)', page)
    if len(pieces) != 2 or "</html>" not in pieces[1] or "\ufffd" in page:
        raise ValueError("Missing or incomplete upcoming events page")
    end = re.search(r"</div>\s*<footer\b", pieces[1])
    if not end:
        raise ValueError("Missing calendar footer")
    grid = pieces[1][:end.start()]
    if "<!" in grid:
        raise ValueError("Unexpected markup in calendar")
    root = ET.fromstring(re.sub(r"<img\b[^>]*>", "", grid))
    rows = []
    seen = set()
    for card in root:
        if card.tag != "div" or card.get("class") != "event-item" or len(card.findall("a")) != 1:
            raise ValueError("Unexpected item or pagination in event grid")
        link = card.find("a").get("href", "")
        if not re.fullmatch(re.escape(URL) + r"[\w%-]+/", link) or link in seen:
            raise ValueError("Missing, unexpected or duplicate event link")
        seen.add(link)
        title = field(card, 'a/div[@class="event-text"]/h3')
        label = field(card, 'a/div/p[@class="event-date"]')
        first, last = dates(label)
        tags = [field(item, "a") for item in card.findall('ul[@class="event-tags"]/li')]
        if not tags:
            raise ValueError("Missing event tags")
        rows.append(dict(title=title, date_label=label, start_date=first, end_date=last,
                         tags=tags, url=link))
    if not rows:
        raise ValueError("Empty event grid, coverage unknown")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, "Eden Park"), retry_after=retry)))
        else:
            print(f"Eden Park error {code} - {message}", file=sys.stderr)
        return code

    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring of an event title or tag")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not args.search.strip():
            raise ValueError("Supply a non-empty search string")
    except ValueError as exc:
        return fail(2, str(exc))

    try:
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=10, max_bytes=1_000_000)
        rows = parse_calendar(page)
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return fail(6, f"Cannot verify Eden Park calendar: {exc}")

    today = datetime.now(NZ).date().isoformat()
    upcoming = [row for row in rows if row["end_date"] >= today]
    if not upcoming:
        return fail(6, "All listings are in the past, upcoming schedule unknown")
    term = (args.search or "").strip().casefold()
    results = [row for row in upcoming if any(term in s.casefold() for s in [row["title"], *row["tags"]])]
    if not results:
        return fail(2, "No matching upcoming title or tag in the visible Eden Park calendar")
    meta = provenance(URL, "Eden Park", latest_data=max(row["end_date"] for row in rows))
    meta.update(timezone="Pacific/Auckland", listed=len(rows), upcoming=len(upcoming),
                matches=len(results), partial=True, paging="single visible grid, venue total unknown")
    if args.json:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        print(f"Eden Park | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{len(results)} matches among {len(upcoming)} upcoming, {len(rows)} listed "
              f"(Auckland dates, {meta['paging']})")
        for row in results:
            print(f"{row['date_label']}  {row['title']}  ({', '.join(row['tags'])})\n  {row['url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
