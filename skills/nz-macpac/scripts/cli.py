#!/usr/bin/env python3
"""Read one keyword results page from Macpac New Zealand."""
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.macpac.co.nz"
BASE = "https://" + HOST
SEARCH = BASE + "/search/go"
SIZE = 12
NOTE = ("NZD including applicable GST. Members prices require membership. "
        "Price dates, size and stock unknown. Store prices may differ.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Tiles(HTMLParser):
    """Keep the linked name, current offer and comparison prices separate."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.cards = []
        self.active = None

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        hidden, field, sales = self.stack[-1][1:] if self.stack else (False, None, False)
        style = re.sub(r"\s+", "", a.get("style") or "").lower()
        hidden = (hidden or tag in ("script", "template", "style", "noscript", "s", "del", "strike")
                  or "hidden" in a or a.get("aria-hidden") == "true"
                  or bool(classes & {"hidden", "d-none", "visually-hidden", "line-through"})
                  or any(word in style for word in ("display:none", "visibility:hidden", "line-through")))
        if "product-tile" in classes:
            self.active = len(self.stack)
            self.cards.append(dict(item=a.get("data-itemid") or "", links=[], offers=[], fields={}))
        if self.active is not None and not hidden:
            card = self.cards[-1]
            key = None
            if tag == "a" and "name-link" in classes:
                card["links"].append(a.get("href") or "")
                key = "name"
            if "price-sales" in classes:
                sales = True
                card["offers"].append(classes)
            if not sales and classes & {"price-standard", "price-was"}:
                key = "standard_price" if "price-standard" in classes else "was_price"
            if sales and classes & {"price-label", "price-value", "clearance-price-range"}:
                key = "label" if "price-label" in classes else "price"
            if key:
                field = []
                card["fields"].setdefault(key, []).append(field)
        self.stack.append((tag, hidden, field, sales))

    def handle_data(self, data):
        if self.active is not None and self.stack:
            _, hidden, field, _ = self.stack[-1]
            if field is not None and not hidden:
                field.append(data)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                if self.active is not None and i <= self.active:
                    self.active = None
                break


def listing(card):
    def value(key):
        chunks, = card["fields"].get(key, [])
        text = " ".join(" ".join(chunks).split())
        if not text or "\ufffd" in text:
            raise ValueError
        return text

    item = card["item"]
    link, = card["links"]
    parts = urlsplit(link)
    if ("\ufffd" in link or not re.fullmatch("[0-9]+(?:-CLEARANCE)?", item)
            or parts.scheme != "https" or parts.netloc != HOST
            or not re.fullmatch(r"/[^/]+/" + item + r"\.html", parts.path)):
        raise ValueError
    classes, = card["offers"]
    label = value("label") if "label" in card["fields"] else None
    if ("club-price" in classes) != (label == "Members") or ("has-sales-price" in classes) != (label in ("Sale", "Now")):
        raise ValueError
    price = value("price")
    amount = r"NZ\$(?:[1-9][0-9]{0,2}(?:,[0-9]{3})*|[0-9]+)\.[0-9]{2}"
    pattern = amount + "(?: - " + amount + ")?"
    if not re.fullmatch(pattern, price):
        raise ValueError
    comparisons = {}
    for key in ("standard_price", "was_price"):
        try:
            text = value(key)
            comparisons[key] = text if re.fullmatch(pattern, text) else None
        except ValueError:
            comparisons[key] = None
    return dict(name=value("name"), item_number=item, label=label, displayed_price=price, url=link,
                **comparisons)


def corrected_term(page, term):
    """Require the original query even when Macpac shows a spelling correction."""
    crumbs = re.findall(r'<span class="res-text">\s*Search Results for:(.*?)</li>', page, re.S)
    if len(crumbs) != 1:
        raise ValueError("Missing or repeated search breadcrumb")
    # Read each linked term separately since the keyword can itself contain quotes.
    names = [html.unescape(s).strip() for s in re.findall(r'<span itemprop="name">([^<]+)</span>', crumbs[0])]
    if (len(names) not in (1, 2) or plain(names[0]) != plain(term)
            or ("Showing results for" in crumbs[0]) != (len(names) == 2)
            or not plain(names[-1]) or any("\ufffd" in name for name in names)):
        raise ValueError("Changed or missing search keyword")
    return names[1] if len(names) == 2 else None


def parse(page, number, term=None):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page:
        raise ValueError("Incomplete Macpac page")
    if "no results were found for your search:" in page:
        notice = re.findall(r'<div class="header-for">\s*Search Results for:\s*<span>([^<]+)</span>\s*</div>\s*'
                            r'<div class="section-header">\s*<p>\s*We\'re sorry, no results were found for your search:'
                            r'\s*<span class="no-hits-search-term">([^<]+)</span>\s*</p>\s*</div>\s*'
                            r'<div class="no-hits-help">', page)
        if (len(notice) != 1 or any(html.unescape(s).strip() != term for s in notice[0])
                or re.search(r"""results-hits|product-tile|page-next|\brel\s*=\s*['"]?next\b|unavailable|unable to load""",
                             page, re.I)):
            raise ValueError("Unverified no-results panel")
        if number != 1:
            raise Invalid("Page outside the empty search results")
        return [], dict(total=0, page=1, next_page=None, paging_complete=True, returned=0,
                        partial=False, skipped=[], skipped_count=0)
    correction = corrected_term(page, term) if term is not None else None
    counts = re.findall(r'<div class="results-hits"[^>]*>\s*([0-9,]+) Products?\s*</div>', page)
    if len(counts) != 1:
        raise ValueError("No verifiable product grid. Macpac can redirect keywords to other pages")
    total = int(counts[0].replace(",", ""))
    expected = min(SIZE, total - (number - 1) * SIZE)
    if not total:
        raise ValueError("Inconsistent empty product grid")
    if expected <= 0:
        raise Invalid(f"Page {number} outside the advertised search range ({total} products)")
    active = set(re.findall(r'<li class="current-page"[^>]*>\s*(\d+)\s*</li>', page))
    more = number * SIZE < total
    if active != ({str(number)} if total > SIZE else set()) or more != ('class="page-next"' in page):
        raise ValueError("Unexpected product page or navigation")
    tiles = Tiles()
    tiles.feed(page)
    tiles.close()
    if len(tiles.cards) > expected:
        raise ValueError("Unexpected product count")
    ids = Counter(c["item"] for c in tiles.cards)
    rows, skipped = [], []
    for pos, card in enumerate(tiles.cards, 1):
        try:
            if ids[card["item"]] != 1:
                raise ValueError
            rows.append(listing(card))
        except ValueError:
            skipped.append(f"card {pos} (item {card['item'] or 'unknown'})")
    if not rows:
        raise ValueError("No verified NZD prices on product grid")
    missing = expected - len(tiles.cards)
    if missing:
        skipped.append(f"{missing} unaccounted product slots")
    return rows, dict(total=total, page=number, next_page=number+1 if more else None, corrected_query=correction,
                      paging_complete=not more and not skipped, returned=len(rows), partial=bool(skipped),
                      skipped=skipped, skipped_count=expected-len(rows))


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
    return body.decode("utf-8", errors="replace"), final


def destination(url, term):
    target = urlsplit(url)
    query = parse_qs(target.query, keep_blank_values=True)
    path = target.path.removesuffix("/")
    start = query.pop("start", ["0"])
    if (target.scheme != "https" or target.netloc != HOST or len(start) != 1
            or query.pop("sz", [str(SIZE)]) != [str(SIZE)]):
        raise ValueError("Unexpected search destination")
    if path == "/search/go":
        accepted = [{"q": [term]}]
    elif re.fullmatch(r"/[a-zA-Z0-9-]+(?:/[a-zA-Z0-9-]+)*", path):
        accepted = [{"search_term": [term]}, {"search_term": [term.lower()]}]
        # Only allow rewrites paired with their observed category paths.
        if (path, term.lower()) in {("/backpacks-range", "backpacks"), ("/sleeping-bags", "sleeping bags")}:
            accepted.append({"search_term": [term.lower()[:-1]]})
        if path == "/puffer-jackets" and term.lower().removesuffix("s") in {"down jacket", "puffer", "puffer jacket"}:
            accepted.append({})
    else:
        raise ValueError("Unrecognised search destination")
    if query not in accepted:
        raise ValueError("Search changed or lost in redirect")
    return target.path, {key: values[0] for key, values in query.items()}, start[0]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("keyword")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = SEARCH

    def meta():
        return provenance(url, "Macpac New Zealand", licence="© Macpac New Zealand Limited")

    try:
        args = parser.parse_args(argv)
        term = " ".join(args.keyword.split())
        if not plain(term) or len(term) > 100 or not 1 <= args.page <= 999:
            raise Invalid("Enter keywords and a page number from 1 to 999")
        offset = (args.page-1) * SIZE
        requested = SEARCH + "?" + urlencode(dict(q=term, start=offset, sz=SIZE))
        url = requested
        page, url = fetch(requested)
        if '<h1 class="product-name" itemprop="name">' in page:
            raise Invalid("Macpac opened a single product. Use broader keywords for a price grid")
        path, search, start = destination(url, term)
        # Retry a reset offset using the category and search term the site supplied.
        if offset and start == "0" and 'class="results-hits"' in page:
            params = {**search, "start": offset, "sz": SIZE}
            page, url = fetch(BASE + path + "?" + urlencode(params))
            next_path, next_search, start = destination(url, term)
            if (next_path, next_search) != (path, search):
                raise ValueError("Changed destination on subsequent page")
        if start != str(offset):
            raise ValueError("Unexpected search offset")
        rows, info = parse(page, args.page, term if "q" in search else None)
        # Verify the echoes and reject out-of-range pages before deciding
        # whether a redirect prevents reporting a successful zero.
        if not rows and url != requested:
            raise ValueError("Cannot verify empty results after a redirect")
        note = NOTE
        if info.get("corrected_query"):
            note += f' Macpac showed results for "{info["corrected_query"]}" for the query "{term}".'
        if "q" not in search:
            note += " Macpac redirected this search to a category. Check item names against the keyword."
        if not rows:
            note += " None listed. Stock and prices unknown."
        return result_envelope(rows, dict(meta(), **info, query=term, note=note))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Macpac listings ({exc})", meta())


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print("Page", m["page"], "•", m["returned"], "of", m["total"], "• Next", m["next_page"] or "none")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        print(m["note"])
        for row in doc["results"]:
            other = "".join(f" • {label} {row[key]}" for key, label in
                            (("standard_price", "Standard"), ("was_price", "Was")) if row[key])
            print(row["item_number"], row["name"], "•", row["label"] or "", row["displayed_price"] + other, row["url"])
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
