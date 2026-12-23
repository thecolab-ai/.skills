#!/usr/bin/env python3
"""Read one public events page at Christchurch Art Gallery."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://christchurchartgallery.org.nz"
INDEX = ROOT + "/exhibitions/?section=events"
EVENTS = ROOT + "/events"
OWNER = "Christchurch Art Gallery Te Puna o Waiwhetū"
SLUG = r"[a-z0-9][a-z0-9_-]*"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def required(pattern, source, label):
    values = re.findall(pattern, source, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError(f"Expected one {label}")
    return clean(values[0])


def page_url(page):
    return INDEX if page == 1 else f"{ROOT}/exhibitions/?section=events&p={page}"


def cards(document, page):
    _, heading, tail = document.partition("<h3>All events</h3>")
    section = tail.split("</main>")[0]
    items = re.split(r'<div class="item-listing type-event(?: is-featured)?">', section)[1:]
    if not heading or not items or section.count('class="item-listing ') != len(items):
        raise ValueError("Missing or changed event cards")
    next_page = None
    if "next-page" in section or "Load more" in section:
        link = required(r'<a\s+href="([^"]+)"\s+class="next-page">', section, "next page")
        if ROOT + link != page_url(page + 1) or len(items) != 12:
            raise ValueError("Unexpected pagination or short page")
        next_page = page + 1
    elif len(items) >= 12:
        raise ValueError("Full page without a continuation link. Further events unknown.")
    rows = []
    for item in items:
        slug = required(r'<a href="/events/(' + SLUG + r')">\s*<div class="category-wrap">', item, "event ID")
        category = required(r'<span class="en-span">(.*?)</span>', item, "category")
        title = required(r'<h4>(.*?)</h4>', item, "title")
        dates = required(r'<div class="date-wrap">(.*?)</div>', item, "date text")
        rows.append(dict(id=slug, url=f"{EVENTS}/{slug}", category=category, title=title, when=dates))
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Repeated event IDs")
    return rows, next_page


def detail(document, slug):
    title = required(r'<meta property="og:title" content="([^"]+)">', document, "event title")
    category = required(r'<h4 class="event-type">(.*?)</h4>', document, "event category")
    raw, = re.findall(r'<h4 class="event-type">[^<]*</h4><div class="text">(.*?)</div>', document, re.S)
    header = [clean(part) for part in re.split(r"</p>|<br\s*/?>", raw) if clean(part)]
    if not header:
        raise ValueError("Missing event schedule")
    options = []
    if 'name="occurrence"' in document:
        select, = re.findall(r'<select [^>]*name="occurrence"[^>]*>(.*?)</select>', document, re.S)
        options = [clean(v) for v in re.findall(r'<option value="[0-9]+"[^>]*>(.*?)</option>', select, re.S)]
        if not options or not all(options) or len(options) != select.count("<option value="):
            raise ValueError("Incomplete session options")
    return dict(id=slug, title=title, category=category, url=f"{EVENTS}/{slug}",
                schedule_and_venue=header, session_options=options or None)


def lookup(args):
    url = INDEX
    try:
        parser = Parser(description=__doc__)
        commands = parser.add_subparsers(required=True, dest="command")
        listing = commands.add_parser("list", help="one page of All events")
        listing.add_argument("--page", default=1, type=int)
        show = commands.add_parser("show", help="read a published event header by ID")
        show.add_argument("id")
        for cmd in (listing, show):
            cmd.add_argument("--json", action="store_true")
        opts = parser.parse_args(args)
        if opts.command == "list":
            if opts.page < 1:
                raise InputError("Page must be positive")
            url = page_url(opts.page)
        else:
            if not re.fullmatch(SLUG, opts.id):
                raise InputError("Use the event ID from list")
            url = EVENTS + "/" + opts.id
        body, _, final = nzfetch.fetch_bytes(url, timeout=12, max_bytes=1_000_000, expect_json=False,
                                             allowed_hosts={"christchurchartgallery.org.nz"})
        document = body.decode("utf-8")
        if final != url or "</main>" not in document or "</body>" not in document:
            raise ValueError("Unexpected redirect or incomplete page")
        today = required(r'data-current_date="([^"]+)"', document, "calendar date")
        if today != datetime.now(NZ).date().isoformat():
            raise ValueError(f"Calendar date {today} differs from today in Christchurch")
        notice = None
        if 'id="alert-banner"' in document:
            notice = required(r'class="banner-text">(.*?)<a [^>]*class="close"', document, "gallery notice")
        meta = provenance(url, OWNER)
        meta.update(calendar_date=today, time_zone="Pacific/Auckland", gallery_notice=notice)
        if opts.command == "list":
            rows, following = cards(document, opts.page)
            complete = opts.page == 1 and following is None
            meta.update(page=opts.page, next_page=following, complete=complete,
                        total=len(rows) if complete else None)
        else:
            rows = [detail(document, opts.id)]
            meta.update(total=1, complete=True, currency="NZD",
                        caveat="Event header only. May include past dates. Session options do not establish availability.")
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if "HTTP 404" in str(exc) and url != INDEX:
            return error_envelope(2, "Unknown event or page number", provenance(url, OWNER))
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify gallery page: {exc}", provenance(url, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Calendar {meta['calendar_date']} | Pacific/Auckland | NZD")
        if meta["gallery_notice"]:
            print(meta["gallery_notice"])
        if "page" in meta:
            print(f"Page {meta['page']} | {meta['returned']} events | next {meta['next_page'] or 'none'}")
        else:
            print(meta["caveat"])
        for row in data["results"]:
            print(f"\n{row['title']} [{row['id']}] | {row['category']}\n{row['url']}")
            if "when" in row:
                print(row["when"])
            else:
                print(*row["schedule_and_venue"], sep="\n")
                for option in row["session_options"] or []:
                    print(f"Session option: {option}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
