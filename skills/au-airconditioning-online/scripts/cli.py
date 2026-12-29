#!/usr/bin/env python3
"""Read one model or brand search page from Airconditioning Online Australia."""
import argparse
from datetime import date, datetime, timezone
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

HOST = "www.airconditioning-online.com.au"
BASE = "https://" + HOST
PRODUCT = re.compile(re.escape(BASE) + r"/product/[\w%-]+/")
NOTE = ("AUD including GST, excluding delivery. Price refresh unknown. Search can include accessories, "
        "indoor units and installed packages. Check titles, regions and options. No stock or eligibility check.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", raw)).split())


def search_term(value):
    # Keep model hyphens and case in the WooCommerce query and paging links.
    value = re.sub("[\"'\x60´ʻʼ‘-‟′-‶＇]", "", html.unescape(value))
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[‐-―−]", "-", value).split())


def search_url(term, page):
    path = "/" if page == 1 else f"/page/{page}/"
    return BASE + path + "?" + urlencode({"s": term, "post_type": "product"})


def row(name, link, price, excerpt, categories):
    require(name and PRODUCT.fullmatch(link) and "\ufffd" not in name + price + excerpt + "".join(categories),
            "Unrecognised product")
    # Sale cards repeat the old and current prices for screen readers, then list savings.
    price = re.sub(r'<span class="screen-reader-text">.*?</span>', "", price, flags=re.S)
    price, _, saved = price.partition('<div class="saved-sale">')
    struck = re.findall(r"<del\b[^>]*>(.*?)</del>", price, flags=re.S)
    original = text(struck[0]) if len(struck) == 1 else ""
    saving = text(saved).removeprefix("Save:").strip()
    amount = r"\$\s*\d[\d,]*\.\d\d"
    active = re.sub(r"<del\b[^>]*>.*?</del>", "", price, flags=re.S)
    price = text(unstruck_prices(active))
    require(not price or re.search(amount, price), "Missing displayed price")

    def capacity(label):
        matches = re.findall(r"(?<![\d.,/-])(\d+(?:\.\d+)?)\s*kW\s+" + label + r"\b(?!\s*:)", text(excerpt), re.I)
        matches += re.findall(r"\b" + label + r":\s*(\d+(?:\.\d+)?)\s*kW\b", text(excerpt), re.I)
        return matches[0] if len(matches) == 1 else None

    return dict(name=name, url=link, categories=categories, price_text_aud=price or None,
                original_price_text_aud=original if re.fullmatch(amount, original) else None,
                saving_text_aud=saving if re.fullmatch(amount, saving) else None,
                cooling_kw=capacity("Cooling"), heating_kw=capacity("Heating"))


def rated_capacity(page, name):
    """Only take rated kW from an explicitly labelled single-model table."""
    readings = {"Cooling": set(), "Heating": set()}
    for table in re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S):
        cells = [[text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
                 for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)]
        if not cells or len(cells[0]) != 5 or cells[0][:4] != [
                "Section", "Specification", "Condition / Detail", "Unit"]:
            continue
        model = cells[0][4]
        if not model or model.casefold() not in name.casefold().split():
            continue
        for label in readings:
            values = [c[4] for c in cells if len(c) == 5 and c[:4] ==
                      ["Rated Capacity", label, "Min / Rated / Max", "kW"]]
            if len(values) == 1 and re.fullmatch(r"\d+(?:\.\d+)?(?: / \d+(?:\.\d+)?){2}", values[0]):
                readings[label].add(values[0].split(" / ")[1])
    for label, values in readings.items():
        if len(values) == 1:
            yield label.lower(), next(iter(values))


def single(p, url, term):
    p = visible_html(p, prices=True)
    require(f'rel="canonical" href="{url}"' in p, "Unexpected product redirect")
    title, = re.findall(r'<h1 class="page-title">(.*?)</h1>', p, re.S)
    price, = re.findall(r'<div class="single-product-price"><p class="price">(.*?)</p>', p, re.S)
    excerpt, = re.findall(r'<div class="description woocommerce-product-details__short-description">(.*?)</div>', p, re.S)
    # A single hit can use an older model slug. Check the main product, excluding related cards.
    evidence = " ".join((text(title), text(excerpt), url.split("/")[-2]))
    require(term.casefold().replace("-", " ") in search_term(evidence).casefold().replace("-", " "),
            "Cannot verify the search term on the redirected product")
    revisions = re.findall(r'property="article:modified_time" content="([^"]+)"', p)
    revision = revisions[0] if len(revisions) == 1 else None
    if revision:
        require(datetime.fromisoformat(revision).tzinfo, "Unknown revision time zone")
    dates = sorted(set(re.findall(r'"priceValidUntil":"([^"]+)","url":"' + re.escape(url), p)))
    require(all(date.fromisoformat(d) >= datetime.now(timezone.utc).date() for d in dates), "Expired listed offer")
    item = row(text(title), url, price, excerpt, [])
    for label, rated in rated_capacity(p, item["name"]):
        item[f"rated_{label}_kw"] = rated
        summary = item[label + "_kw"]
        if summary and float(summary) != float(rated):
            item.setdefault("capacity_conflicts", []).append(label)
    return [item], dict(
        latest_data=revision, price_valid_until=dates, page_items=1, total=1, next_page=None,
        skipped=[], single_product_redirect=True)


class VisibleNotice(HTMLParser):
    """Ignore hidden subtrees, including hidden parents of the notice."""

    def __init__(self, page, message):
        super().__init__()
        self.message = message
        self.hidden = []
        self.found = False
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"):
            return
        attrs = dict(attrs)
        if (tag in ("template", "script", "style", "del", "s", "strike") or "hidden" in attrs
                or (attrs.get("aria-hidden") or "").lower() == "true"
                or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", attrs.get("style") or "", re.I)
                or tag in self.hidden):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden and data.strip() == self.message:
            self.found = True


def results(p, term, page):
    p = visible_html(p, prices=True)
    p = re.sub(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>", "", p, flags=re.I | re.S)
    title, = re.findall(r"<title>(.*?)</title>", p, re.S)
    title = text(title)
    match = re.fullmatch(r"You searched for " + re.escape(term) +
                         r"(?: - Page (\d+) of (\d+))? - Airconditioning Online", title, re.I)
    require(match and int(match[1] or "1") == page, "Unexpected query or page")
    links = re.findall(r'<a class="next page-numbers" href="([^"]+)"', p)
    current = re.findall(r'class="page-numbers current">(\d+)</span>', p)
    require(current == ([str(page)] if re.search(r'class="[^"]*page-numbers', p)
                         else []), "Unexpected page marker")
    numbers = [int(n) for n in re.findall(r'aria-label="Page (\d+)"', p)]
    last = int(match[2]) if match[2] else max(numbers, default=1)
    require(last >= page and [html.unescape(h) for h in links] ==
            ([search_url(term, page + 1)] if page < last else []), "Incomplete pagination")
    header, *cards = p.split('<div class="porto-tb-item product product-col ')
    if "No products were found matching your selection." in p:
        require("\ufffd" not in p, "Damaged search page")
        if re.search(r"""\b(?:under maintenance|scheduled maintenance|unavailable|unable to load|access denied|try again later|load more)\b|(?:rel|aria-label)\s*=\s*['"]?next\b|<a\b[^>]*>\s*next\b""", p, re.I):
            raise ValueError("Unavailable or paginated results")
        require(not cards and not links and last == 1 and not re.search(
            r"Post Title|tb-woo-price|product-col|page-numbers|<template", p), "Contradictory product results")
        message = "No products were found matching your selection."
        panel = re.search(r'<div class="nothing-found-message">\s*<p class="woocommerce-info">\s*'
                          r'No products were found matching your selection\.\s*</p>\s*</div>', p)
        standalone = text(p.split("</title>", 1)[1]) == message
        require(page == 1 and p.count(message) == 1 and (panel or standalone)
                and VisibleNotice(p, message).found, "Missing visible search notice")
        return [], dict(latest_data=None, page_items=0, total=0, next_page=None,
                        skipped=[], single_product_redirect=False)
    require(cards and 'aria-label="Post Title"' not in header and "\ufffd" not in header, "Incomplete search cards")
    rows, skipped, seen = [], [], set()
    for i, card in enumerate(cards, 1):
        name = f"card {i}"
        try:
            titles = re.findall(r'<a aria-label="Post Title" href="([^"]*)">(.*?)</a>', card, re.S)
            if card.count('aria-label="Post Title"') != 1:
                skipped.append(" / ".join(text(raw) for _, raw in titles) or name)
                continue
            (link, raw), = titles
            name = text(raw) or name
            require(text(raw) and link not in seen, "Missing title or duplicate product")
            price, = re.findall(r'<div class="tb-woo-price [^>]+>(.*?)</div>', card, re.S)
            excerpts = re.findall(r'<div class="porto-heading product-excerpt [^>]+>(.*?)</div>', card, re.S)
            categories = [text(s) for s in re.findall(r'rel="tag">([^<]+)</a>', card)]
            rows.append(row(name, link, price, excerpts[0] if len(excerpts) == 1 else "", categories))
            seen.add(link)
        except ValueError:
            skipped.append(name)
    require(rows, "No readable product prices")
    return rows, dict(latest_data=None, page_items=len(cards), total=len(cards) if last == 1 else None,
                      next_page=page + 1 if links else None, skipped=skipped, single_product_redirect=False)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("term", help="Brand, part or model code")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url, retry = BASE + "/", None

    def metadata():
        return provenance(url, "Airconditioning Online", licence="© Airconditioning Online. See terms section 12.")

    try:
        args = parser.parse_args(argv)
        term, page = search_term(args.term), args.page
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9. -]{1,48}", term) or not 1 <= page <= 999:
            raise InputError("Supply one brand or model code and a positive page number up to 999")
        url = search_url(term, page)
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_500_000)
        p = body.decode("utf-8", "replace")
        require("</html>" in p, "Truncated search page")
        if PRODUCT.fullmatch(final) and page == 1:
            url = final
            rows, extra = single(p, url, term)
        else:
            target = urlsplit(final)
            require(target._replace(query="").geturl().rstrip("/") == url.split("?")[0].rstrip("/")
                    and parse_qs(target.query, keep_blank_values=True) == parse_qs(urlsplit(url).query),
                    "Search redirected to another page")
            rows, extra = results(p, term, page)
        missing = [r["name"] for r in rows if not r["price_text_aud"]]
        meta = dict(metadata(), missing_prices=missing, **extra, skipped_count=len(extra["skipped"]),
                    term=term, page=page, returned=len(rows),
                    note=NOTE if rows else "No products listed. Stock unknown. " + NOTE,
                    paging_finished=extra["next_page"] is None,
                    complete=not missing and page == 1 and not extra["next_page"] and not extra["skipped"])
        doc = result_envelope(rows, meta)
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message = (4 if isinstance(exc, nzfetch.Blocked) else 5), f"network error: {exc}"
        retry = exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Cannot verify Airconditioning Online results: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        print(url, meta["retrieved_at"], meta["note"])
        print("Page revision", meta["latest_data"] or "unknown", "Price expiry", meta.get("price_valid_until") or "unknown")
        print(f"Page {page}: {len(rows)} of {meta['page_items']} shown. Total {meta['total'] if meta['total'] is not None else 'unknown'}.")
        if not meta["complete"]:
            print("Partial. Next page", meta["next_page"] or "none", "Skipped", meta["skipped_count"], meta["skipped"])
        for r in rows:
            print(r["name"], r["price_text_aud"] or "price unknown", r["url"])
            if r["original_price_text_aud"]:
                print("  Listed original price", r["original_price_text_aud"])
            if r["saving_text_aud"]:
                print("  Listed saving", r["saving_text_aud"])
            print("  Cooling kW", r["cooling_kw"] or "unknown", "Heating kW", r["heating_kw"] or "unknown")
            for label in ("cooling", "heating"):
                if f"rated_{label}_kw" in r:
                    print("  Table rated", label, "kW", r[f"rated_{label}_kw"],
                          "(differs from summary)" if label in r.get("capacity_conflicts", []) else "")
            if r["categories"]:
                print(" ", ", ".join(r["categories"]))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
