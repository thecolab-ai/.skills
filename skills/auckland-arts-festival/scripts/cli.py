#!/usr/bin/env python3
"""Find Auckland Arts Festival 2027 programme listings."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
import unicodedata
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

from nztime import NZ  # noqa: E402

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "www.aaf.co.nz"
BASE = "https://" + HOST
URL = BASE + "/whats-on"
# Some page selectors are plain numbered links without a rel attribute.
PAGE_LINK = (r"""<a\b[^>]*\shref\s*=\s*["']?(?:(?:https://""" + re.escape(HOST) + r")?"
             + re.escape(urlsplit(URL).path) + r"""/?)?\?(?:[^"'<>]*&(?:amp;)?)?page=\d+""")
OWNER = "Auckland Festival Trust"
ACCESS = {
    "relaxed": "relaxed-performance",
    "nzsl": "nzsl-interpreted-events",
    "audio-described": "audio-described-events",
    "audio-based": "blind-low-vision-audiences",
    "visual": "very-visual-show",
    "wheelchair": "wheelchair-accessible",
    "hearing-loop": "hearing-loop",
    "caption": "closed-captioning",
    "touch-tours": "touch-tours",
    "braille": "braille-large-print",
    "pre-show": "pre-show-information-available",
}
NOTE = ("2027 show listings only. Ranges may include days without performances. "
        "Check each show link for specific accessible sessions, fees and changes. Availability unknown.")



def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return plain(text)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def programme_url(access):
    if access is None:
        return URL
    return URL + "?" + urlencode({"date": "[]", "genre": "[]", "price": "0", "venue": "[]",
                                  "accessibility": json.dumps([ACCESS[access]]),
                                  "free": "0", "sort": "popularity"})


class CheckedFilters(HTMLParser):
    def __init__(self):
        super().__init__()
        self.selected = []

    def handle_starttag(self, tag, attrs):
        if tag != "input":
            return
        fields = dict(attrs)
        if "checked" not in fields:
            return
        if len(fields) != len(attrs):
            raise ValueError("Ambiguous checked filter")
        if (fields.get("type") or "").lower() == "checkbox" and fields.get("class") != "js-filter-date-all":
            self.selected.append((fields.get("name"), fields.get("value")))


def parse(page, access, today, skipped=None):
    page = visible_html(page, prices=True)
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("MARCH 2027" not in page or "</html>" not in page or "\ufffd" in page
            or re.search(PAGE_LINK + "|" + NEXT_REL + r"""|>Load more|pagination""", page, re.I)):
        raise ValueError("Incomplete, paginated or changed festival edition")
    filters = CheckedFilters()
    filters.feed(page)
    filters.close()
    if access:
        if filters.selected != [("accessibility[]", ACCESS[access])]:
            raise ValueError("Festival did not apply the requested accessibility filter")
    elif filters.selected:
        raise ValueError("Unexpected programme filter")
    # The festival renders a grid and a separate schedule view of the same shows.
    grid, sep, schedule = page.partition('<section class="event-list__schedule-group grid-row">')
    cards = grid.split('<div class="event-card ">')[1:]
    pattern = r'<a href="(/whats-on/[a-zA-Z0-9-]+)" class="event-card__link">'
    paths = re.findall(pattern, grid)
    if 'class="event-listings__empty ' in page:
        notice, = re.findall(
            r'<div id="js-events" class="event-listings__body [^"]+">\s*'
            r'<div class="event-listings__empty [^"]+">\s*<p class="heading--block">(.*?)</p>\s*</div>\s*</div>',
            page, re.S)
        if (clean(notice) != "Unfortunately we can't find any event with your search criteria - "
                "reset your filters or try changing your criteria."
                or re.search(r'event-card|event-list__items|unavailable|unable to load|maintenance', page, re.I)):
            raise ValueError("Conflicting festival listings")
        return []
    if (not sep or not cards or len(cards) != len(paths) or len(set(paths)) != len(cards)
            or sorted(paths) != sorted(re.findall(pattern, schedule))
            or page.count('class="event-card__link"') != 2 * len(cards)):
        raise ValueError("Empty, duplicate or inconsistent programme views")
    rows = []
    for path, block in zip(paths, cards):
        try:
            rows.append(listing(block, path, pattern, today))
        except ValueError as exc:
            titles = re.findall(r'<h3 class="event-card__title">(.*?)</h3>', block, re.S)
            title = clean(titles[0]) if len(titles) == 1 else None
            skipped.append(dict(title=title or None, event_url=BASE + path, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable festival listings")
    return rows


def listing(block, path, pattern, today):
    def field(pattern):
        matches = re.findall(pattern, block, re.S)
        if len(matches) != 1 or not clean(matches[0]):
            raise ValueError("Missing or repeated festival listing field")
        return matches[0]

    name = clean(field(r'<h3 class="event-card__title">(.*?)</h3>'))
    dates = clean(field(r'<div class="event-card__date small-caps">(.*?)</div>')).split(" - ")
    days = [datetime.strptime(s + " 2027", "%d %B %Y").date() for s in dates]
    if len(days) > 2 or days[-1] < days[0]:
        raise ValueError("Unexpected festival date range")
    venue = clean(field(r'<ul class="event-card__venue">(.*?)</ul>'))
    labels = field(r'<ul class="event-card__tags tags">(.*?)</ul>')
    tags = [clean(unstruck_prices(tag)) for tag in re.findall(r'<li class="tag[^"]*">(.*?)</li>', labels, re.S)]
    if (not tags or not all(tags) or len(tags) != labels.count("<li")
            or re.findall(pattern, block) != [path]):
        raise ValueError("Changed festival tags or event link")
    free = any(t.casefold() in ("free", "free event") for t in tags)
    return dict(title=name, venue=venue, start_date=days[0].isoformat(),
                end_date=days[-1].isoformat(), range_ended=days[-1] < today,
                tags=tags, free_label=free, event_url=BASE + path)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--access", choices=ACCESS, help="festival accessibility showlist")
    parser.add_argument("--free", action="store_true", help="only shows tagged Free or FREE EVENT")
    parser.add_argument("--search", help="title or venue substring")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = fold(args.search.strip()) if args.search is not None else None
        if term == "":
            raise Invalid("Supply non-empty search words")
        url = programme_url(args.access)
        page = fetch_text(url, allowed_hosts=[HOST], timeout=12, max_bytes=1_500_000)
        today = datetime.now(NZ).date()
        skipped = []
        shows = parse(page, args.access, today, skipped)
        rows = [s for s in shows if (not args.free or s["free_label"])
                and (not term or term in fold(s["venue"]) or term in fold(s["title"]))]
        meta = provenance(url, OWNER, latest_data="2027")
        note = ("All matches have ended. " if rows and all(r["range_ended"] for r in rows) else "") + NOTE
        if skipped:
            note += f" Skipped {len(skipped)} unverifiable listings. " + ", ".join(s["event_url"] for s in skipped)
        if not shows:
            note += " No shows listed. Availability unknown."
        meta.update(access_filter=args.access, listed=len(shows) + len(skipped), matches=len(rows),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    timezone="Pacific/Auckland", paging_complete=True, update_date=None, warning=note)
        if shows and not rows:
            result = error_envelope(6 if skipped else 2, "No matching verified listing in this selection. " + note, meta)
        else:
            result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} of {meta['listed']} listed | {args.access or 'all shows'} | one page | Pacific/Auckland")
        print(note)
        for r in rows:
            print(r["title"], r["venue"], r["start_date"], r["end_date"],
                  "past range" if r["range_ended"] else "date range", ", ".join(r["tags"]), r["event_url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
