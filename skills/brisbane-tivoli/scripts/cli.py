#!/usr/bin/env python3
"""Read the public Upcoming Events gig guide for The Tivoli Brisbane."""
import unicodedata
import html
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "thetivoli.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/events"
OWNER = "The Tivoli"
AEST = timezone(timedelta(hours=10))
NOTE = ("Dates and labels as listed. No label means availability unknown. Keep repeated dates separate. "
        "Ranges do not confirm individual sessions. No revision date or live stock.")
UNREADABLE = re.compile(r'<(?:s|strike|del)\b|\shidden\b|line-through|display\s*:\s*none'
                        r'|visibility\s*:\s*hidden|\ufffd', re.I)
PAGING = re.compile(r"""\brel\s*=\s*['"]?next\b|load more|pagination|data-next-page""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query != requested.query):
        raise ValueError("Redirect changed the requested source or query")
    return body.decode("utf-8", "replace")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def one(pattern, text):
    item, = re.findall(pattern, text, re.S)
    return item


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def date_bounds(raw):
    # A range sometimes omits the second month. Validate the calendar,
    # but return only the printed line, without expanding it into sessions.
    line = clean(raw)
    match = re.fullmatch(r"([A-Z][a-z]{2} \d{1,2}) ([A-Z][a-z]{2})"
                         r"(?: [-–] ([A-Z][a-z]{2} \d{1,2})(?: ([A-Z][a-z]{2}))?)?"
                         r" (\d{4})(?: (.+))?", line)
    if not match:
        raise ValueError
    first, month, last, last_month, year, status = match.groups()
    if "sold-out-theme" in raw and not status:
        raise ValueError
    dates = []
    for day, mon in [(first, month), (last or first, last_month or month)]:
        day_text = f"{day} {mon} {year}"
        date = datetime.strptime(day_text, "%a %d %b %Y").date()
        if date.strftime("%a") != day[:3]:
            raise ValueError
        dates.append(date)
    if dates[0] > dates[1]:
        raise ValueError
    return line, dates


def date_line(raw, today):
    line, dates = date_bounds(raw)
    return line, dates[1] < today


def show(card, today):
    media = one(r'<a href="(/events/[a-zA-Z0-9_-]+)" class="media [^"]*"', card)
    link, body = one(r'<a href="([^"]+)" class="image-body"[^>]*>(.*?)</a>', card)
    if link != media or UNREADABLE.search(card):
        raise ValueError
    title = clean(one(r"^\s*<div>(.*?)</div>", body))
    subtitle = one(r'<div class="image-subtitle">(.*?)</div>', body)
    bylines = re.findall(r'<div class="image-byline">(.*?)</div>', body)
    byline = clean(bylines[0]) if bylines else None
    if not title or 'class="image-title"' not in body or clean(body) != " ".join(
            x for x in (title, byline, clean(subtitle)) if x):
        raise ValueError
    dates = [date_line(part, today) for part in re.split(r"<br\s*/?>", subtitle)]
    if all(past for _, past in dates):
        raise ValueError
    return dict(title=title, byline=byline, date_lines=[line for line, _ in dates],
                includes_past_dates=any(past for _, past in dates), url=BASE + link)


def search_text(text):
    return re.sub(r"\band\b", "&", text)


def parse(page, today, query=None, include_byline=False):
    page = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I)
    if ("<title>Upcoming Events - The Tivoli</title>" not in page or "</html>" not in page
            or PAGING.search(page)):
        raise ValueError("Unexpected, incomplete or paginated gig guide")
    block = one(r' data-events>(.*?)<div class="back-to-top\b', page)
    cards = re.split(r'(?=<div class="image-container )', block)[1:]
    if not cards:
        raise ValueError("No verifiable event cards in the gig guide")
    if len(cards) < block.count('class="image-body"'):
        raise ValueError("Missing or incomplete event listing")
    links = Counter(re.findall(r'<a href="([^"]+)" class="image-body"', block))
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            row = show(card, today)
            if links[row["url"].removeprefix(BASE)] != 1:
                raise ValueError
            rows.append(row)
        except ValueError:
            name = clean(" ".join(re.findall(r'<span class="image-title"[^>]*>([^<]*)</span>', card)))
            skipped.append(f"Show {pos} {name}".strip())
    if not rows:
        raise ValueError("No verifiable upcoming shows")
    if query:
        fields = ("title", "byline") if include_byline else ("title",)
        literal = plain(query)
        term = search_text(literal)

        def matches(value):
            text = plain(value)
            return literal in text or term in search_text(text)

        rows = [r for r in rows if any(matches(r[k]) for k in fields)]
        if not rows:
            if skipped:
                raise ValueError("No verified match. Skipped " + ", ".join(skipped))
            raise Invalid("No matching show in the gig guide")
    meta = source()
    meta.update(total=len(cards), returned=len(rows), partial=bool(skipped), skipped_count=len(skipped),
                skipped=skipped, paging_complete=True, timezone="Australia/Brisbane", warning=NOTE)
    return result_envelope(rows, meta)


def add_details(data):
    if len(data["results"]) != 1:
        raise Invalid("Narrow the search to one show for --details")
    row, = data["results"]
    page = fetch_text(row["url"], allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
    page = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I)
    if ("</html>" not in page or PAGING.search(page)
            or clean(one(r"<h1\b[^>]*>(.*?)</h1>", page)) != row["title"]):
        raise ValueError("Unexpected show page")
    block = one(r'<div class="event-performances">(.*?)<hr\s*/?>', page)
    parts = block.split('<div class="event-performance flex">')[1:]
    if not parts or len(parts) < block.count("<time "):
        raise ValueError("Unrecognised performance list")
    bounds = [date_bounds(line)[1] for line in row["date_lines"]]
    sessions, skipped, printed = [], [], []
    for pos, part in enumerate(parts, 1):
        try:
            stamp, raw = one(r'<time\b[^>]* datetime="([^"]+)"[^>]*>(.*?)</time>', part)
            day = datetime.fromisoformat(stamp).date()
            if (date_bounds(raw)[1] != [day, day] or not any(a <= day <= b for a, b in bounds)
                    or UNREADABLE.search(part)):
                raise ValueError
            printed.append(clean(raw))
            sessions.append(clean(part))
        except ValueError:
            skipped.append(f"{row['title']} performance {pos}")
    if not sessions:
        raise ValueError("No verifiable performances")
    # A range can cover several performances. For individual listings,
    # compare the dates and ticket labels including repeated occurrences.
    if all(a == b for a, b in bounds):
        if len(parts) != len(bounds) or Counter(printed) - Counter(row["date_lines"]):
            raise ValueError("Guide dates or ticket labels differ from the show page")
    if skipped:
        meta = data["meta"]
        meta["partial"] = True
        meta["skipped"].extend(skipped)
        meta["skipped_count"] = len(meta["skipped"])
    price = None
    for block in re.findall(r'<div class="event-(?:price|attribute)"[^>]*>.*?</div>', page, re.S):
        if UNREADABLE.search(block):
            raise ValueError("Unverifiable price or admission conditions")
    if 'class="event-price"' in page:
        price = clean(one(r'<div class="event-price">\s*<h4[^>]*>Price</h4>\s*<div>(.*?)</div>', page))
    info = [clean(x) for x in re.findall(r'<div class="event-attribute">(.*?)</div>', page, re.S)]
    row.update(performances=sessions, price=price or None, info=info)


def source():
    return provenance(URL, OWNER, licence="© The Tivoli and rights holders. Restricted non-commercial use.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--title", type=str.strip, help="Case-insensitive title fragment")
    group.add_argument("--search", type=str.strip, help="Search guide titles and bylines")
    parser.add_argument("--details", action="store_true", help="Read one matching show page for session details")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = args.search if args.search is not None else args.title
        if query is not None and not plain(query):
            raise Invalid("Supply non-empty search text")
        if args.details and not query:
            raise Invalid("Use --title or --search with --details")
        page = fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
        data = parse(page, datetime.now(AEST).date(), query, args.search is not None)
        if args.details:
            add_details(data)
        return data
    except Invalid as exc:
        return error_envelope(2, str(exc), source())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              source(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify gig guide: {exc}", source())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "shows.", m["timezone"], m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for row in data["results"]:
            print(row["title"], row["byline"] or "", row["url"])
            if row["includes_past_dates"]:
                print("Includes past dates")
            print(*row["date_lines"], sep="\n")
            if "performances" in row:
                print(*row["performances"], sep="\n")
                print("Price", row["price"] or "unknown", "| Info", " | ".join(row["info"]) or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
