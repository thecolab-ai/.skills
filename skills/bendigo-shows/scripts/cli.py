#!/usr/bin/env python3
"""Read one public programme page from Bendigo Venues & Events."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.bendigoregion.com.au"
BASE = f"https://{HOST}/arts-culture-theatres/"
LISTING = BASE + "whats-on"
ZONE = "Australia/Melbourne"
SIZE = 16
EMPTY = "We couldn't find any results that matched your search criteria."

NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def single(pattern, source):
    match, = re.findall(pattern, source, re.S)
    return match


def query(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--keyword", help="programme search, including descriptions")
    p.add_argument("--page", type=int, default=1, help="page number starting at 1")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    params = {}
    if args.keyword is not None:
        args.keyword = args.keyword.strip()
        if not 1 <= len(args.keyword) <= 128:
            raise InputError("Provide 1 to 128 characters")
        params["keywords"] = args.keyword
    if not 1 <= args.page <= 100:
        raise InputError("Provide a page from 1 to 100")
    if args.page > 1:
        params["page"] = args.page - 1
    return args, LISTING + ("?" + urlencode(params) if params else "")


def alternate(term):
    # Drupal distinguishes both styles, even between titles in the same programme.
    value = "".join(c for c in unicodedata.normalize("NFD", term) if not unicodedata.combining(c))
    value = re.sub(r"[‐‑‒–—―−]", "-", value.translate(str.maketrans("‘’“”", "''\"\"")))
    if len(value) > 2 and value[0] in "\"'" and value[0] == value[-1]:
        return value[1:-1].strip()
    if value == term:
        value = value.replace("'", "’").replace("-", "–")
        value = re.sub(r'"([^"]+)"', r'“\1”', value)
    return value


def pagination(body, args, count):
    if 'class="pagination ' not in body:
        if args.page != 1 or count >= SIZE or "pager__item" in body or NEXT_LINK.search(body):
            raise ValueError("Cannot verify paging")
        return 1
    pager = single(r'<ul class="pagination [^"]*">(.*?)</ul>', body)
    active = text(single(r'<li class="pager__item is-active current">(.*?)</li>', pager))
    match = re.fullmatch(r"Current page ([1-9][0-9]*)", active)
    if not match:
        raise ValueError("Unrecognised current page")
    current = int(match[1])
    # Beyond the end, the listing is empty but the pager stays on its last page.
    if (count and current != args.page) or (not count and current >= args.page):
        raise ValueError("Returned page differs from request")

    def page_for(label):
        href = single(r'<a href="([^"]+)" title="Go to ' + label + r' page"', pager)
        link = urljoin(LISTING, html.unescape(href))
        params = parse_qsl(urlsplit(link).query, keep_blank_values=True, errors="strict")
        index, = [value for key, value in params if key == "page"]
        expected = {"page": index}
        if args.keyword:
            expected["keywords"] = args.keyword
        if (not re.fullmatch("[0-9]+", index)
                or request_key(link) != request_key(LISTING + "?" + urlencode(expected))):
            raise ValueError("Changed page link or keyword")
        return int(index) + 1

    if current > 1 and page_for("previous") != current - 1:
        raise ValueError("Wrong previous page")
    if "pager__item--next" in pager:
        last = page_for("last")
        if count != SIZE or last <= args.page or page_for("next") != args.page + 1:
            raise ValueError("Incomplete page or inconsistent links")
        return last
    if current == 1 or "pager__item--last" in pager or NEXT_LINK.search(pager):
        raise ValueError("Cannot confirm last page")
    return current


def show(card, today):
    link, label = single(r'<a href="([^"]+)" class="listing__title">(.*?)</a>', card)
    venue = text(single(r'<a [^>]*class="listing__location">(.*?)</a>', card))
    if (not text(label) or not venue or "\ufffd" in text(label) + venue
            or not re.fullmatch(re.escape(BASE) + r"(?:event|exhibitions)/[A-Za-z0-9%_-]+", link)):
        raise ValueError("Missing or changed event, venue or link")
    grid, listing = [text(single(r'<span class="listing__date listing__date--' + k + r'">(.*?)</span>', card))
                     for k in ("grid", "list")]
    if grid != listing:
        raise ValueError("Conflicting programme dates")
    days = [datetime.strptime(part, "%d %b %Y").date() for part in grid.split(" - ")]
    if not 1 <= len(days) <= 2 or days[-1] < days[0]:
        raise ValueError("Unrecognised date range")
    space = re.search(r'<a href="(/arts-culture-theatres/space/[a-zA-Z0-9_-]+)" class="listing__location"', card)
    return dict(title=text(label), venue=venue, venue_url=urljoin(BASE, space[1]) if space else None,
                published_dates=grid, start=days[0].isoformat(),
                end=days[-1].isoformat(), ended_before_today=days[-1] < today, url=link)


def parse(page, args, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if (not page.rstrip().endswith("</html>")
            or text(single(r"<title>(.*?)</title>", page)) != "What's On - Capital Venues & Events"):
        raise ValueError("Incomplete or unexpected programme")
    form = single(r'<form [^>]*id="views-exposed-form-cve-events-whats-on-tiles-and-list"[^>]*>(.*?)</form>', page)
    if "\ufffd" in form or html.unescape(single(r'name="keywords" value="([^"]*)"', form)) != (args.keyword or ""):
        raise ValueError("Search not applied")
    body = single(r' grid-list__listing">(.*?)</main>', page)
    cards = body.split('<div class="listing__item ')[1:]
    listing, nav, tail = body.partition('<nav class="pager"')
    if not cards and text(listing) == EMPTY + " Try changing your filters or search terms to try again.":
        if 'class="listing__title"' in page or NEXT_LINK.search(page) or re.search(
                r"""pagination|pager__item|<script|<!--|<template|[?&]page=""", listing, re.I):
            raise ValueError("Inconsistent empty programme")
        if nav:
            if args.page == 1 or tail.count("</nav>") != 1 or text(tail.split("</nav>")[1]):
                raise ValueError("Incomplete or inconsistent pager")
            pagination(body, args, 0)
        if args.page > 1:
            raise InputError("Page beyond the programme.")
        return [], 1, []
    titles = [card.count('class="listing__title"') for card in cards]
    if (not 1 <= len(cards) <= SIZE or EMPTY in text(body)
            or any(count > 1 for count in titles) or sum(titles) != page.count('class="listing__title"')):
        raise ValueError("Empty or incomplete programme page")
    last = pagination(body, args, len(cards))
    links = Counter(re.findall(r'<a href="([^"]+)" class="listing__title"', body))
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            row = show(card, today)
            if links[row["url"]] > 1:
                raise ValueError("Repeated event link")
            rows.append(row)
        except ValueError as exc:
            label = re.search(r'class="listing__title">(.*?)</a>', card, re.S)
            skipped.append(dict(position=pos, title=text(label[1]) if label else None, reason=str(exc)))
    if not rows:
        raise ValueError(f"No verifiable listings. Skipped {len(skipped)}: {skipped}")
    return rows, last, skipped


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict")))


def read(argv, today=None):
    meta = provenance(LISTING, "Bendigo Venues & Events, City of Greater Bendigo",
                      licence="© Bendigo Venues & Events. No open licence found.")
    try:
        args, url = query(argv)
        meta.update(time_zone=ZONE, page=args.page, keyword=args.keyword)
        today = today or datetime.now(ZoneInfo(ZONE)).date()

        def load(args, url):
            meta.update(source_url=url, applied_keyword=args.keyword)
            body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=700_000)
            if request_key(final) != request_key(url):
                raise ValueError("Redirect changed endpoint or search parameters")
            return parse(body.decode("utf-8"), args, today)

        rows, last, skipped = load(args, url)
        if not rows and args.keyword:
            variant = alternate(args.keyword)
            if variant and variant != args.keyword:
                rows, last, skipped = load(*query(["--keyword=" + variant]))
        meta.update(pages=last, next_page=args.page + 1 if args.page < last else None,
                    returned=len(rows), total=len(rows) + len(skipped) if last == 1 else None,
                    skipped_count=len(skipped), skipped=skipped, partial=last > 1 or bool(skipped),
                    paging_complete=last == 1, local_date=today.isoformat(), warnings=[
                        "One programme page. The site may match keywords outside the title. Update date unknown.",
                        "Listed date ranges can include gaps. Performance times, changes and availability unknown."])
        if skipped:
            meta["warnings"].append(f"Skipped {len(skipped)} listings: {skipped}")
        if args.keyword != meta["applied_keyword"]:
            meta["warnings"].append(f'No exact search results. Retried with {meta["applied_keyword"]!r}.')
        if not rows:
            meta["warnings"].append("No shows listed. Future performances unknown.")
        if any(r["ended_before_today"] for r in rows):
            meta["warnings"].append("Includes past listings. Programme may be stale.")
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Bendigo programme: {exc}", meta)


def main(argv):
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"© Bendigo Venues & Events | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']} records | page {m['page']} of {m['pages']} | {ZONE}",
              "(partial)" if m["partial"] else "")
        print(*m["warnings"], sep="\n")
        for r in data["results"]:
            print(r["published_dates"], r["title"], r["venue"], r["url"], sep=" | ")
            if r["venue_url"]:
                print("Venue", r["venue_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
