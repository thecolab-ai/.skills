#!/usr/bin/env python3
"""Read one public QPAC season search page, including its access labels."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit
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


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    return body.decode("utf-8", "replace")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def field(card, name, optional=False):
    items = re.findall(rf'<(?:span|div) class="card__{name}">(.*?)</(?:span|div)>', card, re.S)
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
    description = re.search(r'<div class="card__description">(.*?)</div>', card, re.S)
    if not description:
        raise ValueError("incomplete description")
    return dict(description=text(description[1]) or None, title=field(card, "heading-base"),
                kicker=field(card, "heading-kicker", True),
                when=when, venue=venue, accessibility_labels=labels, url=ROOT + path)


def parse(page, query, number, skipped=None):
    if "</html>" not in page or "Queensland Performing Arts Centre (QPAC)</title>" not in page:
        raise ValueError("incomplete or unexpected QPAC page")
    page = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    echo, = re.findall(r'id="Query" name="Query" value="([^"]*)"', page)
    if html.unescape(echo) != query:
        raise ValueError("server did not confirm the search term")
    _, section = page.split('<section class="search-results">')
    listing, end, _ = section.partition("</section>")
    if not end:
        raise ValueError("incomplete listing")
    has_next = re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*['"]?next\b""", page, re.I)
    if re.fullmatch(r'\s*<div class="search-results__no-results">\s*No results found\.\s*</div>\s*', listing):
        # The separate Just Announced section before the search contains season cards.
        if (has_next
                or re.search(r"""\bclass\s*=\s*['"]?search-results__(?:count|page)\b""", page, re.I)
                or '<article class="card --season"' in section):
            raise ValueError("inconsistent empty results")
        return 0, 1, []
    total, = re.findall(r'class="search-results__count">(\d+) matching results?</div>', listing)
    (current, pages), = re.findall(r'class="search-results__page">Page (\d+) of (\d+)</div>', listing)
    total, current, pages = map(int, (total, current, pages))
    if not total or (total + 9) // 10 != pages or (current == pages and has_next):
        raise ValueError("inconsistent results count")
    if number > pages:
        raise InputError(f"request a page from 1 to {pages}")
    if number != current:
        raise ValueError("QPAC returned a different page")
    cards = re.findall(r'<article\b([^>]*)>(.*?)</article>', listing, re.S)
    expected = min(10, total - 10 * (current - 1))
    if (len(cards) != expected or listing.count("<article") != expected or listing.count("</article>") != expected
            or listing.count("card__link") != sum(card.count("card__link") for _, card in cards)):
        raise ValueError("truncated or changed season list")
    if skipped is None:
        skipped = []
    results, seen = [], set()
    for pos, (attributes, card) in enumerate(cards, 1):
        try:
            if attributes.strip() != 'class="card --season"' or card.count("card__link") != 1:
                raise ValueError("unrecognised season card")
            row = season(card)
            if row["url"] in seen:
                raise ValueError("repeated season")
        except ValueError:
            heading = re.search(r'<span class="card__heading-base">(.*?)</span>', card, re.S)
            link = re.search(r'href="(/whats-on/[^"]+)"', card)
            name = (text(heading[1]) if heading else "") or (link[1] if link else "")
            skipped.append(f"card {pos}" + (f" ({name})" if name else ""))
            continue
        seen.add(row["url"])
        results.append(row)
    if not results:
        raise ValueError(f"No verifiable seasons. Skipped {len(skipped)}: " + ", ".join(skipped))
    return total, pages, results


def search(args):
    original = " ".join((args.query or "").split())
    folded = plain(original)
    if args.query is not None and (not folded or len(original) > 100):
        raise InputError("enter a keyword of 1–100 characters")
    if args.page < 1:
        raise InputError("page must be positive")
    skipped = []
    # Stripping an apostrophe can broaden a successful search (e.g. Handel’s).
    queries = [original]
    if folded != original.casefold() and len(folded) <= 100:
        queries.append(folded)
    for query in queries:
        params = {"query": query} if query else {}
        if args.page > 1:
            params["page"] = args.page
        url = URL + ("?" + urlencode(params) if params else "")
        page = fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=700000)
        total, pages, rows = parse(page, query, args.page, skipped)
        if total:
            break
    if args.page > pages:
        raise InputError("Page outside search results")
    meta = provenance(url, PUBLISHER, licence="All rights reserved")
    meta.update(total=total, page=args.page, pages=pages, returned=len(rows), paging_complete=pages == 1,
                next_page=args.page + 1 if args.page < pages else None, latest_data=None,
                timezone="Australia/Brisbane", warning=WARNING if rows else "No listings found. Ticket availability unknown.")
    if skipped:
        meta.update(skipped=skipped, skipped_count=len(skipped), paging_complete=False)
        meta["warning"] += f" Skipped {len(skipped)}: " + ", ".join(skipped)
    return result_envelope(rows, meta)


def display(payload):
    m = payload["meta"]
    print(f"QPAC | page {m['page']} of {m['pages']} | {m['returned']} of {m['total']} listings")
    print(m["warning"])
    for r in payload["results"]:
        print(" | ".join(x for x in (r["kicker"], r["title"], r["when"] or "date unknown", r["venue"]) if x))
        if r["description"]:
            print(r["description"])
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
