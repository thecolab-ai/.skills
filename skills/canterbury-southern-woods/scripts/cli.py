#!/usr/bin/env python3
"""Read Southern Woods catalogue results and plant size offers."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit, quote_plus

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.southernwoods.co.nz"
BASE = f"https://{HOST}"
URL = BASE + "/buy-plants-online/"
OWNER = "Southern Woods Tree Nursery"
SLUG = r"[\w-]+"
NOTE = ("Retail NZD each including GST, excluding freight. Bulk prices are conditional. "
        "Stock messages are online labels only. Stock and price update times unknown. "
        "Confirm availability with the nursery, especially for preorders.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(fragment):
    text = re.sub(r"<br\s*/?>", " ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def product_key(text):
    # Keep the actual request and displayed spelling intact.
    text = unicodedata.normalize("NFC", text.casefold()).translate(str.maketrans("āēīōū", "aeiou"))
    text = re.sub("[\\\"'\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", text)
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).split())


def same_request(url, final):
    # Query order, equivalent escaping and a closing slash can change on redirect.
    def parts(value):
        u = urlsplit(value)
        return (u.scheme, u.netloc.lower(), u.path.removesuffix("/"),
                sorted(parse_qsl(u.query, keep_blank_values=True, errors="strict")))

    return parts(url) == parts(final)


def page_url(query, page):
    path = "" if page == 1 else f"page/{page}/"
    return f"{BASE}/{path}?s={quote_plus(query)}&post_type=product"


def catalogue(body, query, page):
    body = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", body, flags=re.I | re.S)
    title, = re.findall(r'<h1\b[^>]*>(.*?)</h1>', body, re.S)
    if product_key(plain(title)) != product_key(f"Search results for: {query}"):
        raise ValueError("Unexpected search results")
    # The widget is also present on populated pages. Check the filter tally first.
    tallies = re.findall(r'<span class="prdctfltr_showing">(.*?)</span>', body, re.S)
    if any(plain(label) == "No products found" for label in tallies):
        if len(tallies) != 1:
            raise ValueError("Ambiguous product count")
        if (not re.search(r"</html>\s*$", body, re.I)
                or not re.search(r'<div class="[^"]*no-search-results-widget[^"]*"[^>]*>\s*'
                                 r'<div class="elementor-widget-container">\s*<h2>Oh No! No products were found\.</h2>', body)
                or re.search(r"""woocommerce-loop-product|type-product|page-numbers|woocommerce-result-count|rel\s*=\s*['"]next|unavailable|unable to load|maintenance""", body, re.I)):
            raise ValueError("Inconsistent empty product search")
        if page > 1:
            raise Invalid("Search page out of range")
        return [], dict(total=0, page=1, pages=1, paging_complete=True, skipped=[], next_url=None, note="No products listed for this search. Stock unknown.")
    count, = re.findall(r'<p class="woocommerce-result-count">\s*([\d,]+) results?\s*</p>', body)
    total = int(count.replace(",", ""))
    card_pattern = re.compile(r'<li class="product type-product\b[^>]*>(.*?)</li>', re.S)
    cards = card_pattern.findall(body)
    if len(cards) != body.count('<li class="product type-product') or "</html>" not in body:
        raise ValueError("Truncated product list")
    if not cards or 'class="woocommerce-loop-product__title"' in card_pattern.sub("", body) or len(cards) > total:
        raise ValueError("Incomplete results")
    nav = re.findall(r'<nav class="woocommerce-pagination"[^>]*>(.*?)</nav>', body, re.S)
    last = 1
    if nav:
        links, = nav
        current, = re.findall(r'aria-current="page"[^>]*>(\d+)</span>', links)
        # After an ellipsis the nursery's aria-label can be off by one.
        # Check the displayed numbers against the actual destinations.
        numbered = re.findall(r'<a [^>]*class="page-numbers" href="([^"]+)">(\d+)</a>', links)
        if not numbered or any(not same_request(page_url(query, int(n)), html.unescape(href))
                               for href, n in numbered):
            raise ValueError("Inconsistent numbered page links")
        last = max(int(current), *(int(n) for _, n in numbered))
        next_links = re.findall(r'<a class="next page-numbers" href="([^"]+)"', links)
        if (int(current) != page or len(next_links) != int(page < last)
                or (next_links and not same_request(page_url(query, page + 1), html.unescape(next_links[0])))):
            raise ValueError("Inconsistent page links")
    if page > last or (last == 1) != (len(cards) == total):
        raise ValueError("Missing or unexpected pages")
    if tallies:
        tally, = map(plain, tallies)
        if total == 1 and tally == "Showing the single result":
            start = end = size = 1
        else:
            span = re.fullmatch(r"Showing ([\d,]+) - ([\d,]+) of ([\d,]+) results", tally)
            if not span:
                raise ValueError("Unknown product range")
            start, end, size = (int(value.replace(",", "")) for value in span.groups())
        if (size != total or start < 1 or end > size or end - start + 1 != len(cards)
                or (start == 1) != (page == 1) or (end == size) != (page == last)):
            raise ValueError("Incomplete product range")
        # A final page can be short. Its offset tells us the preceding page size.
        per_page = len(cards) if page < last or page == 1 else (start - 1) // (page - 1)
        if (not per_page or start != (page - 1) * per_page + 1
                or last != (total + per_page - 1) // per_page):
            raise ValueError("Product range disagrees with page numbers")
    rows, skipped = [], []
    link = re.compile(rf'<a href="{re.escape(BASE)}/shop/({SLUG})/"')
    counts = Counter(slug for card in cards for slug in link.findall(card))
    for i, card in enumerate(cards, 1):
        try:
            label, = re.findall(r'<h2 class="woocommerce-loop-product__title">(.*?)</h2>', card, re.S)
            slug, = link.findall(card)
            if not plain(label) or counts[slug] != 1:
                raise ValueError
            common = re.findall(r'<div class="product-common-name">([^<]+)</div>', card)
            rows.append(dict(name=plain(label), slug=slug, product_url=f"{BASE}/shop/{slug}/",
                             common_name=plain(common[0]) if len(common) == 1 else None))
        except ValueError:
            skipped.append(f"#{i} {plain(card)[:80]}")
    if not rows:
        raise ValueError(f"No verifiable product links. Skipped {len(skipped)} cards {skipped}")
    return rows, dict(total=total, page=page, pages=last, paging_complete=last == 1, skipped=skipped,
                      next_url=page_url(query, page+1) if page < last else None, catalogue_updated=None)


def price(text):
    amount, = re.findall(r"\$\s*([0-9,]+\.\d{2})(?!\d)", text)
    if not re.fullmatch(r"(?:[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+|0)\.\d{2}", amount) or amount == "0.00":
        raise ValueError("Unexpected price")
    return amount.replace(",", "")


def offer(item, sizes):
    key = item["attributes"]["attribute_pa_pot-size"]
    (grade, size, preorder), = sizes[key]
    if (item["variation_is_visible"] is not True or item["variation_is_active"] is not True
            or not size or item["backorders_allowed"] is not preorder):
        raise ValueError("Unverified offer")
    table = item["price_html"]
    main, = re.findall(r'<tr class="product-price-row">(.*?)</tr>', table, re.S)
    basis = re.findall(r'<span class="price-(?:each|tax)">(.*?)</span>', main, re.S)
    if list(map(plain, basis)) != ["Each", "NZ$ (inc GST)"]:
        raise ValueError("Changed currency or price basis")
    current = re.findall(r"<ins\b[^>]*>(.*?)</ins>", main, re.S)
    value = price(plain(current[0] if len(current) == 1 else main))
    if type(item["display_price"]) not in (int, float) or float(value) != item["display_price"]:
        raise ValueError("Inconsistent display price")
    tiers = re.findall(r'<div class="bulk-price-from">(.*?)</div>\s*<div class="bulk-price-amount">(.*?)</div>', table, re.S)
    if len(tiers) != table.count('class="bulk-price"') or ("Bulk Pricing" in table and not tiers):
        raise ValueError("Incomplete bulk prices")
    bulk = [dict(condition=plain(label), each_nzd=price(plain(amount))) for label, amount in tiers]
    message, = re.findall(r'<div class="product-availability"[^>]*>(.*?)</div>', table, re.S)
    if not plain(message) or any(not t["condition"] for t in bulk):
        raise ValueError("Incomplete conditions")
    return dict(pot_size=size, grade=grade or None, each_nzd=value, bulk=bulk,
                availability=plain(message), stock_label=plain(item["availability_html"]) or None,
                backorders_allowed=preorder)


def common_name(body):
    # Only the heading widget immediately following this product's title.
    names = re.findall(
        r'<h1 class="product_title[^"]*">[^<]*</h1>\s*</div>\s*</div>\s*'
        r'<div [^>]*data-widget_type="heading.default">\s*<div class="elementor-widget-container">\s*'
        r'<div class="elementor-heading-title elementor-size-default">([^<]+)</div>', body)
    return plain(names[0]) if len(names) == 1 else None


def growth(body):
    blocks = re.findall(r'<div class="product-growth">(.*?)</ul>\s*</div>', body, re.S)
    if len(blocks) != 1:
        return {}
    labels = {"Growth Rate": "growth_rate", "Height after 5 years": "height_after_5_years",
              "Height when mature": "mature_height"}
    values = {}
    for label, value in re.findall(r"<li><label>([^<]+):</label>\s*<span>([^<]+)</span></li>", blocks[0]):
        if label in labels and plain(value):
            if labels[label] in values:
                return {}
            values[labels[label]] = plain(value)
    return values


def plant(body, url):
    if re.findall(r'<link rel="canonical" href="([^"]+)"', body) != [url]:
        raise ValueError("Unexpected product or unknown slug")
    title, = re.findall(r'<h1 class="product_title[^"]*">(.*?)</h1>', body, re.S)
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', body)
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not plain(title) or not updated.tzinfo or updated > datetime.now(timezone.utc):
        raise ValueError("Missing plant name or invalid page date")
    count, = re.findall(r'data-total="(\d+)"', body)
    meta = dict(plant=plain(title), latest_data=stamp, stock_updated=None, note=NOTE, total=int(count),
                paging_complete=True, skipped=[], common_name=common_name(body), growth=growth(body))
    if count == "0":
        notice, = re.findall(r'<div class="variation-out-of-stock">(.*?)</div>', body, re.S)
        if not plain(notice) or 'class="pot-size-variation' in body or 'data-product_variations="[{' in body:
            raise ValueError("Missing or conflicting notice")
        meta.update(offer_count=0, total=1)
        return [dict(notice=plain(notice))], meta
    raw, = re.findall(r'data-product_variations="([^"]+)"', body)
    items = json.loads(html.unescape(raw))
    if not isinstance(items, list) or not items or len(items) != int(count):
        raise ValueError("Incomplete option data")
    sizes = {}
    for key, order, grade, size in re.findall(
            r'<div class="pot-size-variation[^"]*" data-attribute="([^"]+)" data-backorder="(true|false)">\s*'
            r'<div class="grade">([^<]*)</div>\s*<div class="pot-size">([^<]*)</div>', body, re.S):
        sizes.setdefault(key, []).append((plain(grade), plain(size), order == "true"))
    counts = Counter()
    for item in items:
        attrs = item.get("attributes") if isinstance(item, dict) else None
        key = attrs.get("attribute_pa_pot-size") if isinstance(attrs, dict) else None
        if isinstance(key, str):
            counts[key] += 1
    for key, occurrences in counts.items():
        if occurrences > 1:
            sizes.pop(key, None)
    rows = []
    for i, item in enumerate(items, 1):
        try:
            rows.append(offer(item, sizes))
        except (ValueError, KeyError, TypeError):
            attrs = item.get("attributes") if isinstance(item, dict) else None
            meta["skipped"].append(f"#{i} {attrs or 'unknown size'}")
    if not rows:
        raise ValueError("No readable plant offers")
    return rows, meta


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--page", type=int, default=1)
    detail = commands.add_parser("plant")
    detail.add_argument("slug")
    for child in (search, detail):
        child.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            query = " ".join(args.query.split())
            if not product_key(query) or len(query) > 100 or args.page < 1:
                raise Invalid("Enter 1 to 100 characters and a positive page number")
            url = page_url(query, args.page)
        else:
            if not re.fullmatch(SLUG, args.slug) or len(args.slug) > 200:
                raise Invalid("Use the product slug from search")
            url = f"{BASE}/shop/{args.slug}/"
        content, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=3_000_000)
        body = content.decode("utf-8")
        if same_request(url, final):
            if args.command == "plant":
                rows, info = plant(body, url)
            else:
                rows, info = catalogue(body, query, args.page)
        elif (args.command == "search" and args.page == 1
              and re.fullmatch(rf"{re.escape(BASE)}/shop/({SLUG})/", final)):
            title, = re.findall(r'<h1 class="product_title[^"]*">(.*?)</h1>', body, re.S)
            terms = re.findall(r"\w+", product_key(query))
            common = common_name(body)
            product = product_key(" ".join([plain(title), final.split("/")[-2], common or ""]))
            if (not terms or not all(term in product for term in terms)
                    or not plain(title) or re.findall(r'<link rel="canonical" href="([^"]+)"', body) != [final]):
                raise ValueError("Unverified single product redirect")
            rows = [dict(name=plain(title), slug=final.split("/")[-2], product_url=final, common_name=common)]
            info = dict(total=1, page=1, pages=1, paging_complete=True, skipped=[], next_url=None)
        else:
            raise ValueError("Nursery URL changed or lost search parameters")
        meta = provenance(url, OWNER)
        meta.update(**info, returned=len(rows), partial=bool(info["skipped"]), skipped_count=len(info["skipped"]))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.UnexpectedReply as exc:
        if exc.status == 404:
            message = "Unknown plant slug" if args.command == "plant" else "Search page out of range"
            return error_envelope(2, f"{message} (HTTP 404)", provenance(url, OWNER))
        return error_envelope(6, f"Unexpected nursery response. {exc}", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify nursery data. {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} of {total} records".format(**meta))
        if not data["results"]:
            print(meta["note"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        if "page" in meta:
            print("Page {page} of {pages} | catalogue update unknown".format(**meta))
            for row in data["results"]:
                print(row["name"], row["common_name"] or "Common name unknown", row["slug"],
                      row["product_url"], sep=" | ")
        else:
            print("{plant} | page modified {latest_data} | single page".format(**meta))
            if meta["common_name"]:
                print(meta["common_name"])
            for key, value in meta["growth"].items():
                print(key.replace("_", " ").capitalize(), value)
            print(NOTE)
            for row in data["results"]:
                if "notice" in row:
                    print(row["notice"])
                    continue
                print(row["pot_size"], row["grade"] or "grade unknown", "NZD", row["each_nzd"],
                      row["availability"], row["stock_label"] or "stock count unknown", sep=" | ")
                for tier in row["bulk"]:
                    print(" ", tier["condition"], "NZD", tier["each_nzd"], "each")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
