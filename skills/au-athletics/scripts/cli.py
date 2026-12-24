#!/usr/bin/env python3
"""Read one page of Australian Athletics events starting in a given date range."""
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Australian Athletics"
URL = "https://www.athletics.com.au/event-calendar/"
CREDIT = "© Australian Athletics. All rights reserved."
NOTICE = ("Start dates only, as printed in the calendar. No time zone or update time supplied. "
          "Cards can repeat. Links may be generic. Results, entry status and changes unconfirmed.")
SIZE = 25


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def day(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise Invalid("Use YYYY-MM-DD")
    return datetime.strptime(value, "%Y-%m-%d").date()


def source(start, end, page):
    path = "" if page == 1 else f"page/{page}/"
    return f"{URL}{path}?event_start_date={start}&event_end_date={end}"


def clean(text):
    return " ".join(unescape(text).split())


def card(block):
    title, = re.findall(r'class="eventsCards__title">([^<]+)</div>', block)
    fields = re.findall(r'class="eventsCards__label">([^<]+)</div>\s*'
                        r'<div class="eventsCards__value">([^<]*)</div>', block)
    if (not clean(title) or [key for key, _ in fields] != ["Event Date(s)", "Category", "Region", "Location", "Level"]
            or block.count('class="eventsCards__value"') != len(fields)):
        raise ValueError("Unexpected event fields")
    dates, category, region, location, level = [clean(v) or None for _, v in fields]
    if not dates or not region or not category:
        raise ValueError("Incomplete event card")
    span = [datetime.strptime(part, "%d %b %Y").date() for part in dates.split(" - ")]
    if len(span) > 2 or span[-1] < span[0]:
        raise ValueError("Unexpected date range")
    links = re.findall(r'<a href="([^"]*)"[^>]*class="eventsCards__link">\s*<span>([^<]+)</span>', block)
    if len(links) != block.count('class="eventsCards__link"'):
        raise ValueError("Unexpected link markup")
    urls, malformed = {}, []
    for value, label in links:
        key = {"NSW Aths": "event_url", "Visit": "event_url", "View": "event_url", "Results": "results_url"}.get(clean(label))
        if not key or key in urls:
            raise ValueError("Unexpected link label or duplicate")
        link = unescape(value)
        parts = urlsplit(link)
        if (parts.scheme != "https" or not re.fullmatch(r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}", parts.netloc)
                or re.search(r"[\s\\]", link) or "://" in parts.path):
            malformed.append(key)
            link = None
        urls[key] = link
    return dict(title=clean(title), start=span[0].isoformat(), end=span[-1].isoformat(),
                category=category, region=region, location=location, level=level,
                event_url=urls.get("event_url"), results_url=urls.get("results_url"), omitted_links=malformed)


def parse(text, start, end, page):
    if "</html>" not in text or "\ufffd" in text:
        raise ValueError("Incomplete response")
    for field, value in (("start", start), ("end", end)):
        if set(re.findall(f'<input [^>]*name="event_{field}_date"\\s+value="([^"]*)"', text)) != {str(value)}:
            raise ValueError("Calendar did not confirm the requested dates")
    blocks = re.findall(r'<article class="bde-loop-item ee-post">(.*?)</article>', text, re.S)
    count = len(blocks)
    if (count > SIZE or count != text.count("<article") or count != text.count('class="eventsCards__card"')
            or count != text.count('class="eventsCards__title"')):
        raise ValueError("Inconsistent event counts")
    pages = 1
    if "bde-posts-pagination" in text:
        nav, = re.findall(r'bde-posts-pagination (.*?)</ul>', text, re.S)
        active, = re.findall(r'class="is-active"[^>]+>(\d+)</a>', nav)
        numbers = [int(x) for x in re.findall(r'>(\d+)</a>', nav)]
        pages = max(numbers)
        if int(active) != page or pages < 2:
            raise ValueError("Wrong page returned")
    if page > pages or (page < pages and count != SIZE):
        raise ValueError("Missing or inconsistent pagination")
    if pages == 1 and count == SIZE:
        pages = None  # A full first page without navigation cannot confirm the total.
    if page == pages or pages is None:
        # Both arrows sit in "prev-next" boxes, so drop that name to tell them apart by wording.
        empty_page.no_next_page(text.replace("prev-next", "arrows"))
    if not count:
        # The site prints no notice, only an empty feed under the requested dates.
        shown = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", text, flags=re.S | re.I)
        if len(re.findall(r'<div id="dt-post-feed"[^>]*>\s*</div>', shown)) != 1:
            raise ValueError("No events, but the calendar feed is not an empty list")
        empty_page.check(text, query=str(start))
    rows = [card(b) for b in blocks]
    prior = start.isoformat()
    for index, row in enumerate(rows):
        if not prior <= row["start"] <= end.isoformat():
            raise ValueError("Unexpected calendar order or date outside request")
        prior = row["start"]
        row["duplicate_on_page"] = any(all(other[k] == row[k] for k in ("title", "location", "start", "end"))
                                       for other in rows[:index])
    return rows, pages


def lookup(args):
    end = args.through or args.start
    if end < args.start or args.page < 1:
        raise Invalid("Require ordered dates and positive page")
    url = source(args.start, end, args.page)
    text = nzfetch.fetch_text(url, allowed_hosts={"www.athletics.com.au"}, timeout=25, max_bytes=2000000, same_page=True)
    rows, pages = parse(text, args.start, end, args.page)
    meta = provenance(url, OWNER, licence=CREDIT, latest_data=max((r["end"] for r in rows), default=None))
    meta.update(page=args.page, pages=pages, returned=len(rows), paging_complete=pages == 1,
                total_cards=len(rows) if pages == 1 else None,
                next_page=args.page + 1 if pages and args.page < pages else None,
                notice=NOTICE)
    if not rows:
        meta["notice"] += " No events listed for the requested dates. Check with the organiser for schedule changes."
    if pages is None:
        meta["notice"] = "Full page without navigation. Coverage unknown. " + NOTICE
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("start", type=day, help="first start date YYYY-MM-DD")
    parser.add_argument("--through", type=day, help="inclusive last start date, default same day")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Calendar unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Unverified calendar. {exc}", provenance(URL, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"], CREDIT)
        print(f"{meta['returned']} cards on page {meta['page']} of {meta['pages'] or 'unknown'}.", meta["notice"])
        for row in data["results"]:
            print(*(row[k] or "unknown" for k in ("start", "end", "title", "location", "region", "category", "level")),
                  "Event " + (row["event_url"] or "unknown"), "Results " + (row["results_url"] or "unknown"),
                  "repeated listing" if row["duplicate_on_page"] else "", sep=" | ")
            if row["omitted_links"]:
                print("Unusable source links omitted", *row["omitted_links"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
