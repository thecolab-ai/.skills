#!/usr/bin/env python3
"""Read one page of Theatre Royal Hobart's advertised programme."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.theatreroyal.com.au"
SOURCE = ROOT + "/what-s-on"
OWNER = "Theatre Royal Hobart"
ZONE = "Australia/Hobart"
LICENCE = "Copyright Theatre Royal Hobart. No open licence stated."
NOTE = "One programme page. Times can change and may include past sessions. Availability unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def show(card, zone):
    path = single(r'about="(/shows/[a-z0-9-]+)"', card)
    title = text(single(r"<h4>(.*?)</h4>", card))
    summary = text(single(r'class="date-range (?:multiple|single)-dates">(.*?)</div>', card))
    venues = re.findall(r'field--name-field-location [^"]*">(.*?)</div>', card, re.S)
    if not title or len(venues) > 1 or len(venues) != card.count("field--name-field-location"):
        raise ValueError("Missing title or unexpected venue layout")
    times = re.findall(r'<time datetime="([^"]+)">(.*?)</time>', card, re.S)
    if not times or len(times) != card.count("<time"):
        raise ValueError("Missing performance times")
    sessions = []
    for value, label in times:
        local = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(zone)
        if local.second or local.strftime("%a, %m/%d/%Y - %H:%M") != text(label):
            raise ValueError("UTC and displayed performance times disagree")
        sessions.append(local.isoformat(timespec="minutes"))
    if len(times) == 1:
        displayed = datetime.strptime(summary, "%a %d %b %Y %I:%M %p")
        if displayed != local.replace(tzinfo=None):
            raise ValueError("Wrong single performance label")
    elif not summary.endswith(f"({len(times)} performances)"):
        raise ValueError("Performance count differs from advertised number")
    return dict(title=title, venue=text(venues[0]) if venues else None, date_label=summary,
                performances=sessions, url=ROOT + path)


def page_count(page, number, count):
    if not 1 <= count <= 12:
        raise ValueError("Empty or unexpected programme page")
    if 'class="pager-nav' not in page:
        if number != 1 or count == 12 or "pagination" in page or "pager__item" in page:
            raise ValueError("Cannot verify paging")
        return 1
    nav = single(r'class="pager-nav[^"]*".*?</nav>', page)
    links = re.findall(r'<a href="\?field_show_categories_target_id=All&amp;field_location_target_id=All&amp;'
                       r'page=(\d+)" title="(Current page|Go to page \d+)">', nav)
    total = len(links)
    if (number > total or "ellipsis" in nav or (number < total and count != 12)
            or nav.count('title="Go to page ') + nav.count('title="Current page"') != total):
        raise ValueError("Incomplete pagination")
    for pos, (index, label) in enumerate(links, 1):
        if int(index) != pos - 1 or label != ("Current page" if pos == number else f"Go to page {pos}"):
            raise ValueError("Page sequence or current page changed")
    return total


def parse(page, number, zone):
    if "</html>" not in page:
        raise ValueError("Incomplete programme")
    page = re.sub(r"<script\b.*?</script>", "", page, flags=re.S)
    cards = re.findall(r'<article [^>]+about="/shows/[^"]+".*?</article>', page, re.S)
    if len(cards) != page.count('about="/shows/') or len(cards) != page.count('href="/shows/'):
        raise ValueError("Missing show or changed card layout")
    pages = page_count(page, number, len(cards))
    rows = [show(card, zone) for card in cards]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated show link")
    return rows, pages


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1, help="page number starting at 1")
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Page numbers start at 1")
        if args.page > 1:
            url += f"?page={args.page - 1}"
        zone = ZoneInfo(ZONE)
        page = nzfetch.fetch_text(url, allowed_hosts={"www.theatreroyal.com.au"}, timeout=12, max_bytes=1_000_000)
        rows, pages = parse(page, args.page, zone)
        last = max(t[:10] for row in rows for t in row["performances"])
        if last < datetime.now(zone).date().isoformat():
            raise ValueError("Programme page has only past dates")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=last)
        meta.update(page=args.page, total_pages=pages, returned=len(rows), paging_complete=pages == 1,
                    next_page=args.page + 1 if args.page < pages else None, timezone=ZONE,
                    warning=NOTE, page_updated=None)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing system timezone data"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified programme: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} shows | Page {args.page} of {pages} | {ZONE}\n{NOTE}")
            for row in rows:
                print(f"{row['title']} | {row['venue'] or 'Venue unknown'} | {row['url']}")
                print(", ".join(row["performances"]))
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
