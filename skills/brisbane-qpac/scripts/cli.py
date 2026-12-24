#!/usr/bin/env python3
"""Read one public QPAC season search page, including its access labels."""
import argparse
import html
import json
import re
import sys
from urllib.parse import urlencode
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

HOST = "www.qpac.com.au"
ROOT = f"https://{HOST}"
URL = ROOT + "/whats-on/"
PUBLISHER = "Queensland Performing Arts Trust"
WARNING = ("One results page. Pages can overlap or have different totals. Undated index, freshness unknown. "
           "Season labels only, Brisbane AEST (UTC+10). No confirmation of sessions, tickets or current access.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def field(card, name, optional=False):
    items = re.findall(rf'<(?:span|div) class="card__{name}">(.+?)</(?:span|div)>', card, re.S)
    if optional and not items and f"card__{name}" not in card:
        return None
    if len(items) != 1 or not text(items[0]):
        raise ValueError(f"missing or ambiguous {name}")
    return text(items[0])


def season(card):
    path, = re.findall(r'<a class="card__link" href="(/whats-on/(?:[a-z0-9-]+/)+)"', card)
    details, = re.findall(r'<div class="card__season-details">(.*?)<div class="card__description">', card, re.S)
    venue = field(details, "location")
    when = field(details, "date-range", optional=True)
    if text(details) != " ".join(filter(None, (when, venue))):
        raise ValueError("unrecognised season details")
    labels = [text(x) for x in re.findall(r'<i class="accessibility-icon [^"]+" title="([^"]+)"', card)]
    if (len(labels) != card.count("accessibility-icon") or not all(labels)
            or bool(labels) != ("card__accessibility" in card)):
        raise ValueError("changed accessibility labels")
    return dict(title=field(card, "heading-base"), kicker=field(card, "heading-kicker", True),
                when=when, venue=venue, accessibility_labels=labels, url=ROOT + path)


def parse(page, query, number):
    if "</html>" not in page or "Queensland Performing Arts Centre (QPAC)</title>" not in page:
        raise ValueError("incomplete or unexpected QPAC page")
    echo, = re.findall(r'id="Query" name="Query" value="([^"]*)"', page)
    if html.unescape(echo) != query:
        raise ValueError("server did not confirm the search term")
    _, section = page.split('<section class="search-results">')
    listing, end, _ = section.partition("</section>")
    if not end:
        raise ValueError("incomplete listing")
    if 'class="search-results__no-results"' in listing and text(listing) == "No results found.":
        raise InputError("QPAC found no listings. Check the term and page.")
    total, = re.findall(r'class="search-results__count">(\d+) matching results?</div>', listing)
    (current, pages), = re.findall(r'class="search-results__page">Page (\d+) of (\d+)</div>', listing)
    total, current, pages = map(int, (total, current, pages))
    if not total or (total + 9) // 10 != pages:
        raise ValueError("inconsistent results count")
    if number > pages:
        raise InputError(f"request a page from 1 to {pages}")
    if number != current:
        raise ValueError("QPAC returned a different page")
    cards = re.findall(r'<article class="card --season">(.*?)</article>', listing, re.S)
    expected = min(10, total - 10 * (current - 1))
    if any(n != expected for n in (len(cards), listing.count("<article"), listing.count("card__link"))):
        raise ValueError("truncated or changed season list")
    results = [season(c) for c in cards]
    if len({r["url"] for r in results}) != expected:
        raise ValueError("repeated season in listing")
    return total, pages, results


def search(args):
    query = " ".join(args.query.split()) if args.query is not None else ""
    if args.query is not None and not 1 <= len(query) <= 100:
        raise InputError("enter a keyword of 1–100 characters")
    if args.page < 1:
        raise InputError("page must be positive")
    params = {"query": query} if query else {}
    if args.page > 1:
        params["page"] = args.page
    url = URL + ("?" + urlencode(params) if params else "")
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=700000)
    total, pages, rows = parse(page, query, args.page)
    meta = provenance(url, PUBLISHER, licence="All rights reserved")
    meta.update(total=total, page=args.page, pages=pages, returned=len(rows), paging_complete=pages == 1,
                next_page=args.page + 1 if args.page < pages else None, latest_data=None,
                timezone="Australia/Brisbane", warning=WARNING)
    return result_envelope(rows, meta)


def display(payload):
    m = payload["meta"]
    print(f"QPAC | page {m['page']} of {m['pages']} | {m['returned']} of {m['total']} listings")
    print(WARNING)
    for r in payload["results"]:
        print(" | ".join(x for x in (r["kicker"], r["title"], r["when"] or "date unknown", r["venue"]) if x))
        print("Access labels", ", ".join(r["accessibility_labels"]) or "unknown")
        print(r["url"])
    print(m["source_url"], m["retrieved_at"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="QPAC keyword search")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    machine = "--json" in argv
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"QPAC listing error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(URL, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
