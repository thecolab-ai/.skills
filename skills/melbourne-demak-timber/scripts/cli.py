#!/usr/bin/env python3
"""Read one Demak Timber retaining wall catalogue page in Melbourne."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.demak.com.au"
SHOP = f"https://{HOST}/shop/"
BASE = SHOP + "product-category/retaining-walls/"
NOTE = ("Undated AUD catalogue. Ranges do not identify individual options. "
        "Unlabelled units and GST treatment unknown. No stock or freight check.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def page_url(n):
    return BASE if n == 1 else BASE + f"page/{n}/"


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def pagination(page, n):
    nav, = re.findall(r'<nav class="woocommerce-pagination"[^>]*>(.*?)</nav>', page, re.S)
    current, = re.findall(r'aria-current="page" class="page-numbers current">(\d+)</span>', nav)
    require(int(current) == n, "Wrong page")
    numbers = [n]
    for link, number in re.findall(r'class="page-numbers" href="([^"]+)">(\d+)</a>', nav):
        require(link == page_url(int(number)), "Conflicting page links")
        numbers.append(int(number))
    require(len(numbers) > 1, "Missing page links")
    last = max(numbers)
    for rel, target in (("prev", n - 1 if n > 1 else None), ("next", n + 1 if n < last else None)):
        head = re.findall(rf'<link rel="{rel}" href="([^"]+)"', page)
        visible = re.findall(rf'class="{rel} page-numbers" href="([^"]+)"', nav)
        require(head == visible == ([page_url(target)] if target else []), "Changed pagination")
    return last


def normal_title(title):
    return clean(title).translate(str.maketrans("“”‘’–", "\"\"''-"))


def product(card, data):
    ident, = re.findall(r'<li class="product type-product post-(\d+)\b', card)
    require(not re.search(r"<li\b[^>]*(?:\shidden\b|display\s*:\s*none|line-through)", card, re.I),
            "Hidden card")
    require(data["id"] == int(ident) and "\ufffd" not in card, "Product mismatch")
    (url, title), = re.findall(r'<h3 class="product-title">\s*<a href="([^"]+)">([^<]+)</a>\s*</h3>', card)
    links = re.findall(r'<a href="([^"]+)" class="(?:product-images|show_details_button)"', card)
    require(links == [url, url] and re.fullmatch(re.escape(SHOP) + r"(?:[a-z0-9-]+/)+", url)
            and normal_title(title) == normal_title(data["name"]) and clean(title), "Changed title or URL")
    sku, = re.findall(r'data-product_sku="([^"]*)"', card)
    markup, = re.findall(r'<div class="fusion-price-rating">(.*?)</div>', card, re.S)
    require(not re.search(r"<(?:del|s|strike)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden|<[^>]+\shidden\b",
                          markup, re.I), "Withdrawn price")
    prices = re.findall(r"<bdi>(.*?)</bdi>", markup, re.S)
    amounts = [clean(price).replace(" ", "") for price in prices]
    require(len(amounts) in (1, 2) and all(re.fullmatch(r"\$\d+\.\d{2}", v) for v in amounts), "Invalid price")
    low = amounts[0][1:]
    require(data["prices"]["currency_minor_unit"] == 2 and Decimal(low) * 100 == data["prices"]["price"],
            "Price mismatch")
    expected = "$ " + low
    high = None
    if len(amounts) == 2:
        high = amounts[1][1:]
        require(Decimal(high) > Decimal(low), "Invalid range")
        expected += f" — $ {high} Price range: ${low} through ${high}"
    gst = "inc GST" if '<small class="woocommerce-price-suffix">inc GST</small>' in markup else None
    units = re.findall(r'<span class="uom">([^<>]+)</span>', markup)
    unit = clean(units[0]) if units else None
    require(clean(markup) == " ".join(filter(None, (expected, gst, unit))), "Unexpected price or unit")
    return dict(title=clean(title), sku=sku or None, url=url, low_aud=low, high_aud=high, unit=unit, gst_label=gst)


def parse(page, n):
    require("</html>" in page and f'<link rel="canonical" href="{page_url(n)}"' in page and
            'class="entry-title">Retaining Walls</h1>' in page, "Incomplete or different catalogue")
    _, payload = page.split("window.ga4w = { data: ")
    data, _ = json.JSONDecoder().raw_decode(payload)
    require(data["list_name"] == "Category: Retaining Walls" and data["cart"]["totals"]["currency_code"] == "AUD",
            "Wrong category or currency")
    grid, = re.findall(r'<ul class="products clearfix products-\d+">(.*?)</ul>', page, re.S)
    grid = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", grid, flags=re.S)
    cards = re.findall(r"<li\b.*?</li>", grid, re.S)
    require(cards, "No product cards to verify")
    last = pagination(page, n)
    size, = re.findall(r'<li class="current">\s*<a href="\?product_count=(\d+)(?:&paged=1)?">', page)
    require(0 < len(cards) == grid.count("</li>") == len(data["products"]) <= int(size)
            and (n == last or len(cards) == int(size)), "Incomplete product grid")
    links = Counter(re.findall(r'<a href="([^"]+)" class="show_details_button"', grid))
    rows, skipped = [], []
    for pos, (card, item) in enumerate(zip(cards, data["products"]), 1):
        try:
            row = product(card, item)
            require(links[row["url"]] == 1, "Duplicate product")
            rows.append(row)
        except (ValueError, KeyError, TypeError, IndexError):
            skipped.append(dict(position=pos, title=item.get("name") if isinstance(item, dict) else None))
    require(rows, "No verified product cards")
    return rows, dict(page=n, last_page=last, next_page=n + 1 if n < last else None, paging_complete=n == last,
                      page_total=len(cards), returned=len(rows), partial=bool(skipped), skipped=skipped,
                      skipped_count=len(skipped), latest_data=None, currency="AUD", note=NOTE)


def read_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=1200000,
        expect_json=False)
    expected, target = urlsplit(url), urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != expected.netloc
            or target.path.removesuffix("/") != expected.path.removesuffix("/") or target.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", errors="replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        n = parser.parse_args(argv).page
        if not 1 <= n <= 999:
            raise Invalid("Use a positive catalogue page from 1 to 999")
        url = page_url(n)
        page = read_page(url)
        rows, info = parse(page, n)
        return result_envelope(rows, dict(provenance(url, "Demak Timber", licence="© Demak Timber"), **info))
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 2 if exc.status == 404 else 6 if isinstance(
            exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, "Demak Timber"), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, RecursionError) as exc:
        code, message = 6, f"Could not verify Demak catalogue: {exc}"
    return error_envelope(code, message, provenance(url, "Demak Timber"))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print("Demak Timber", m["source_url"], "retrieved", m["retrieved_at"])
        print("Page", m["page"], "of", m["last_page"], "•", m["returned"], "of", m["page_total"], "cards.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in doc["results"]:
            price = row["low_aud"] + ("–" + row["high_aud"] if row["high_aud"] else "")
            print(row["title"], row["sku"] or "SKU unknown", "AUD " + price, row["unit"] or "unit unknown",
                  row["gst_label"] or "GST unknown", row["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
