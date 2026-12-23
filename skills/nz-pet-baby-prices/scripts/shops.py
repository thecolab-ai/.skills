"""One small reader per shop. Each returns raw offers; matching happens in matching.py."""
from __future__ import annotations

import html
import json
import math
import pathlib
import re
import sys
import urllib.parse
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from matching import FOOD, KIND_WORDS, asks_for_food, clean, identity, is_food, parse_size, valid_gtin, variant_text, words  # noqa: E402

# One direct request per page. A shop that refuses is reported, never retried through a proxy.
nzfetch.proxy_url = lambda: ""

TIMEOUT = 15
OWN_UA = "TheColab-nz-pet-baby-prices/1.0 (+https://github.com/thecolab-ai/.skills)"
USER_AGENTS = {"thewarehouse.co.nz": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0"}
CHALLENGE = re.compile(r"<title>\s*(?:Client Challenge|Vercel Security Checkpoint|Just a moment|Access Denied)", re.I)


class PageChanged(Exception):
    """The shop answered but the page no longer has the data in the expected shape."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def fetch(url: str) -> str:
    host = urllib.parse.urlparse(url).hostname or ""
    bare = host.removeprefix("www.")
    # Most shops answer this skill's own name. Two answer only browser-style headers.
    options: dict[str, Any] = {"headers": {"User-Agent": USER_AGENTS.get(bare, OWN_UA)}, "browser_headers": False}
    if bare == "petstock.co.nz":
        options = {}
    body = nzfetch.fetch_text(url, timeout=TIMEOUT, allowed_hosts={bare, "www." + bare}, **options)
    if CHALLENGE.search(body[:5000]):
        raise nzfetch.Blocked("the shop answered with a browser check")
    return body


def is_block(error: Exception) -> bool:
    # Animates answers HTTP 405 to refused networks.
    return isinstance(error, nzfetch.Blocked) or bool(re.search(r"\bHTTP (?:401|403|405|406|429|451)\b", str(error)))


def why(error: Exception) -> str:
    """One short reason from a long fetch message."""
    text = str(error)
    code = re.search(r"\bHTTP (\d{3})\b", text)
    if code:
        return f"HTTP {code.group(1)}"
    if isinstance(error, nzfetch.RateLimited):
        return "HTTP 429, rate-limited or a browser check"
    return "a browser check" if isinstance(error, nzfetch.Blocked) else re.sub(r"https?://\S+", "the page", text)[:160]


def money(value: Any, *, cents: bool = False) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = float(str(value).replace(",", ""))
    except ValueError:
        return None
    amount = amount / 100 if cents else amount
    return round(amount, 2) if math.isfinite(amount) and amount > 0 else None


def load(text: str, what: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise PageChanged(f"{what} is not valid JSON") from exc


class Search:
    """What was asked, and what one shop returned."""

    def __init__(self, shop: "Shop", text: str, wanted: set[str], gtin: str | None, limit: int, get: Callable[..., str]) -> None:
        self.shop, self.text, self.wanted, self.gtin, self.limit, self.get = shop, text, wanted, gtin, limit, get
        self.food = not gtin and asks_for_food(text)
        self.offers: list[dict[str, Any]] = []
        self.source_url = shop.home
        self.left_out: list[dict[str, Any]] = []  # not offers: a match without a price, or another product with a barcode
        self.unrelated = 0
        self.other_titles: list[str] = []
        self.unpriced = 0
        self.more = False
        self.note: str | None = None
        self.failed_pages: list[tuple[str, Exception]] = []

    def quoted(self) -> str:
        return urllib.parse.quote_plus(self.text)

    def relevant(self, *texts: Any, categories: list[str] | None = None) -> bool:
        return self.wanted <= identity({"title": " ".join(clean(t) for t in texts if t), "categories": categories})

    def ignore(self, title: str) -> None:
        """Count a result that lacks a word searched for, and keep a few titles so a near miss is visible."""
        self.unrelated += 1
        if title not in self.other_titles and len(self.other_titles) < 5:
            self.other_titles.append(title)

    def add(self, *, title: Any, price: float | None, url: str, brand: Any = None, variant: Any = None, regular: float | None = None,
            member: bool = False, stock: str = "unknown", stock_text: str | None = None, barcode: Any = None, sku: Any = None,
            categories: list[str] | None = None, seller: str | None = None) -> None:
        # An EAN in the SKU field counts only at full 13-digit length with a valid check digit.
        gtin, source = valid_gtin(barcode), "barcode"
        if not gtin and re.fullmatch(r"\d{13}", str(sku or "")):
            gtin, source = valid_gtin(sku), "sku"
        title, variant = clean(title), variant_text(variant)
        if not title:
            raise PageChanged("a product has no title")
        offer = {
            "shop": self.shop.name, "title": title, "variant": variant or None, "brand": clean(brand) or None, "brand_source": "shop" if brand else None,
            "pack_size": parse_size(title, variant), "price_nzd": price, "list_price_nzd": regular if regular and price and regular > price else None,
            "price_type": "member" if member else "standard", "stock": stock, "stock_text": stock_text,
            "gtin": gtin, "barcode_source": source if gtin else None, "categories": categories or [], "seller": seller,
            "price_time": utc_now(), "source_url": url,
        }
        wanted = gtin == self.gtin if self.gtin else self.relevant(brand, title, variant, categories=categories)
        if wanted and self.food and not is_food(title, variant, categories or []):
            wanted = False  # "dog food" is not a dog toy
        if wanted and price is not None:
            self.offers.append(offer)
            return
        if gtin or wanted:  # a barcode can still show that the shop puts it on several products
            self.left_out.append({**offer, "matches": wanted})
        if wanted:
            self.unpriced += 1
        else:
            self.ignore(title)

    def detail(self, url: str) -> str | None:
        """A single unreadable product page makes the shop's answer partial, not empty."""
        try:
            return self.get(url)
        except nzfetch.FetchError as exc:
            self.failed_pages.append((url, exc))
            if is_block(exc):
                raise
            return None


def json_ld_products(markup: str) -> list[dict[str, Any]]:
    found = []
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", markup, re.S | re.I):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        nodes = data.get("@graph", [data]) if isinstance(data, dict) else data
        found.extend(n for n in nodes if isinstance(n, dict) and n.get("@type") == "Product")
    return found


SCHEMA_STOCK = {"instock": "in_stock", "limitedavailability": "in_stock", "instoreonly": "in_store_only", "outofstock": "out_of_stock", "soldout": "out_of_stock"}


def petdirect(s: Search) -> None:
    s.source_url = f"https://petdirect.co.nz/search?q={s.quoted()}&page=1"
    page = s.get(s.source_url)
    match = re.search(r"window\.__SERVER_STATE__\s*=\s*(\{.*?\});\s*window\.__LOCATION__", page, re.S)
    if not match:
        raise PageChanged("search data not found in the page")
    result = None
    for index in (load(match.group(1), "search data").get("initialResults") or {}).values():
        if isinstance(index, dict) and index.get("results"):
            result = index["results"][0]
            break
    if not isinstance(result, dict) or not isinstance(result.get("hits"), list):
        raise PageChanged("search data has no result list")
    s.more = int(result.get("nbHits") or 0) > len(result["hits"])
    for hit in result["hits"]:
        variants = hit.get("variants")
        if not isinstance(variants, list) or not variants:
            raise PageChanged("a product has no variants")
        title = clean(hit.get("name"))
        for v in variants:
            name = clean(v.get("name"))
            stock = {True: "in_stock", False: "out_of_stock"}.get(v.get("isInStock"), "unknown")
            s.add(title=title, brand=hit.get("brandName"), variant=name.removeprefix(title).strip(" -") or None, price=money(v.get("discountedUnitPrice"), cents=True),
                  regular=money(v.get("rrpPrice"), cents=True), member=bool(v.get("isMemberPrice")), stock=stock, stock_text=v.get("purchasingStatus"),
                  categories=hit.get("categories") or [], url=urllib.parse.urljoin(s.shop.home, str(hit.get("bcCustomUrl") or "")))


def petstock(s: Search) -> None:
    """Petstock's search needs a key from its site code, so products are found in its public sitemap."""
    s.source_url = "https://www.petstock.co.nz/sitemap.xml"
    maps = re.findall(r"<loc>(https://(?:www\.)?petstock\.co\.nz/sitemap-\d+\.xml)</loc>", s.get(s.source_url))
    if not maps:
        raise PageChanged("sitemap index lists no sitemaps")
    # Addresses often leave out "dog" or "dry", so those words count only when nothing else was asked for.
    wanted = s.wanted - KIND_WORDS or s.wanted
    found: dict[str, tuple[int, int, int, int]] = {}  # address: words it lacks, "dog" or "dry" words it lacks, not food, length
    seen = products = 0
    for url in maps:
        for handle in re.findall(r"<loc>https://(?:www\.)?petstock\.co\.nz/products/([^<]+)</loc>", s.get(url)):
            seen += 1
            if "-variant-" in handle:
                continue
            products += 1
            slug = words(urllib.parse.unquote(handle).replace("-", " "))
            if wanted & slug:
                found[handle] = (len(wanted - slug), len(s.wanted - slug), int(s.food and not FOOD.search(handle)), len(slug))
    if not seen:
        raise PageChanged("sitemaps list no products")
    # A colour, flavour or brand may be only on the product page. So open the addresses with the most words first,
    # then others with at least half of the words. No address proves what its page says, so every unopened one counts as unread.
    handles = sorted((h for h in found if 2 * found[h][0] <= len(wanted)), key=lambda h: (found[h], h))
    s.more = products > min(s.limit, len(handles))
    s.note = "Petstock was searched by the words in its product addresses only, so a product whose address uses other words is missed."
    for handle in handles[: s.limit]:
        url = f"https://www.petstock.co.nz/products/{handle}"
        page = s.detail(url)
        if page is None:
            continue
        match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
        product = load(match.group(1), "product data").get("props", {}).get("pageProps", {}).get("product") if match else None
        if not isinstance(product, dict) or not isinstance(product.get("variants"), list):
            raise PageChanged("product data not found in the page")
        groups = [c.get("title") for c in product.get("collectionsInfo") or [] if isinstance(c, dict)]
        for v in product["variants"]:
            stock = {True: "in_stock", False: "out_of_stock"}.get(v.get("inStockInNetwork"), "unknown")
            options = option_text(v.get("selectedOptions") or [], [o.get("value") for o in v.get("selectedOptions") or []])
            s.add(title=product.get("title"), brand=product.get("vendor"), variant=options, price=money(v.get("price")), stock=stock,
                  categories=groups, url=f"{url}-variant-{v['sku']}" if v.get("sku") else url)


def option_text(names: list[Any], values: list[Any]) -> str:
    """Variant options as text. A bare number keeps its option's name: "Size 3", not "3"."""
    names = [clean(n.get("name") if isinstance(n, dict) else n) for n in names] + [""] * len(values)
    return " / ".join(f"{name} {value}".strip() if value.isdigit() else value for name, value in zip(names, map(clean, values)) if value)


def shopify(s: Search) -> None:
    fields = "title,product_type,vendor,variants.title,variants.barcode,variants.sku"
    params = {"q": s.text, "resources[type]": "product", "resources[limit]": 10, "resources[options][fields]": fields}
    s.source_url = f"{s.shop.home}/search/suggest.json?{urllib.parse.urlencode(params)}"
    data = load(s.get(s.source_url), "search response")
    products = data.get("resources", {}).get("results", {}).get("products") if isinstance(data, dict) else None
    if not isinstance(products, list):
        raise PageChanged("search response has no product list")
    # A colour or size is often only in the variant names, which this list leaves out. So a title that lacks a word
    # does not rule a product out: open the titles that lack the fewest words first, and say when some were not opened.
    named = {w for w in s.wanted if not re.search(r"\d", w)}
    products = sorted(products, key=lambda p: len(named - identity({"title": f"{clean(p.get('vendor'))} {clean(p.get('title'))}", "categories": [p.get("type")]})))
    s.more = len(products) >= 10 or len(products) > s.limit
    for item in products[: s.limit]:
        handle = str(item.get("handle") or "")
        if not re.fullmatch(r"[\w%-]+", handle):
            raise PageChanged("a product has no usable address")
        url = f"{s.shop.home}/products/{handle}"
        body = s.detail(url + ".js")
        if body is None:
            continue
        product = load(body, "product response")
        if not isinstance(product.get("variants"), list) or not product["variants"]:
            raise PageChanged("a product has no variants")
        for v in product["variants"]:
            stock = {True: "in_stock", False: "out_of_stock"}.get(v.get("available"), "unknown")
            values = [v.get(f"option{n}") for n in (1, 2, 3)]
            variant = option_text(product.get("options") or [], values) if any(clean(value).isdigit() for value in values) else v.get("title")
            s.add(title=product.get("title"), brand=product.get("vendor"), variant=variant, price=money(v.get("price"), cents=True), regular=money(v.get("compare_at_price"), cents=True),
                  stock=stock, barcode=v.get("barcode"), sku=v.get("sku"), categories=[str(product.get("type") or "")], url=f"{url}?variant={v.get('id')}")


def animates_search(s: Search, text: str) -> tuple[str, dict[str, Any]]:
    base = "searchCriteria"
    params = {f"{base}[requestName]": "quick_search_container", f"{base}[filterGroups][0][filters][0][field]": "search_term",
              f"{base}[filterGroups][0][filters][0][value]": text, f"{base}[pageSize]": s.limit, f"{base}[currentPage]": 1}
    url = f"https://www.animates.co.nz/rest/default/V1/search?{urllib.parse.urlencode(params)}"
    data = load(s.get(url), "search response")
    if not isinstance(data, dict) or not isinstance(data.get("items"), list) or not isinstance(data.get("total_count"), int):
        raise PageChanged("search response has no item list")
    return url, data


def animates(s: Search) -> None:
    s.source_url, data = animates_search(s, s.text)
    # This search has had spells of finding nothing for every query, so a zero counts only while "dog" finds something.
    if not data["items"] and (data["total_count"] or not animates_search(s, "dog")[1]["items"]):
        raise PageChanged("its search finds nothing, even for the word dog")
    s.more = data["total_count"] > len(data["items"])
    for item in data["items"]:
        page = s.detail(f"https://www.animates.co.nz/catalog/product/view/id/{int(item['id'])}")
        if page is None:
            continue
        found = json_ld_products(page)
        if not found:
            raise PageChanged("product data not found in the page")
        product = found[0]
        offers = product.get("offers")
        offer = offers[0] if isinstance(offers, list) and offers else offers if isinstance(offers, dict) else {}
        brand = product.get("brand")
        state = str(offer.get("availability") or "").rsplit("/", 1)[-1]
        s.add(title=product.get("name"), brand=brand.get("name") if isinstance(brand, dict) else brand, price=money(offer.get("price")) if offer.get("priceCurrency") == "NZD" else None,
              stock=SCHEMA_STOCK.get(state.lower(), "unknown"), stock_text=state or None, url=str(product.get("@id") or offer.get("url") or s.shop.home))


def babyfactory(s: Search) -> None:
    s.source_url = f"https://www.babyfactory.co.nz/search?q={s.quoted()}&page=1"
    page = s.get(s.source_url)
    match = re.search(r"window\.category\s*=\s*(\{.*?\});\s*</script>", page, re.S)
    if not match and re.search(r"Sorry,\s+we (?:could not|couldn't) find any products to match your search", html.unescape(page), re.I):
        return
    data = load(match.group(1), "search data") if match else None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise PageChanged("search data not found in the page")
    s.more = int(data.get("totalpages") or 0) > 1
    for item in data["items"]:
        style = item.get("stylecolour") or {}
        if not isinstance(style.get("variants"), list):
            raise PageChanged("a product has no variants")
        for v in style["variants"]:
            state = str(v.get("status") or "")
            stock = {"limitedstock": "in_stock", "instock": "in_stock", "outofstock": "out_of_stock", "soldout": "out_of_stock"}.get(state.lower(), "unknown")
            variant = " / ".join(x for x in (variant_text(style.get("colour")), variant_text(v.get("size"))) if x)
            # The shop's "barcode" field is its own item code.
            s.add(title=item.get("description"), brand=item.get("label"), variant=variant, price=money(v.get("unitprice")), regular=money(v.get("baseunitprice")),
                  stock=stock, stock_text=state or None, url=urllib.parse.urljoin(s.shop.home + "/", str(style.get("urlkey") or "")))


def babycity(s: Search) -> None:
    s.source_url = f"https://www.babycity.co.nz/shop?search={s.quoted()}"
    page = s.get(s.source_url)
    cards = page.split('<div class="col tp-product-item')[1:]
    found = re.search(r"\((\d+) found\)", page)
    if not cards and not (found and found.group(1) == "0"):
        raise PageChanged("search page has neither products nor a zero count")
    s.more = bool(found) and int(found.group(1)) > len(cards)
    prices = [money(tag.group(1)) if (tag := re.search(r'class="oe_currency_value">\s*([\d,.]+)\s*<', card)) else None for card in cards]
    if cards and not any(prices):
        raise PageChanged("no search result has a price")
    for card, price in zip(cards, prices):
        link = re.search(r'<a[^>]*itemprop="name"[^>]*title="([^"]+)"[^>]*href="(/shop/[^"]+)"', card)
        if not link:
            raise PageChanged("a search result has no title")
        code = re.search(r'alt="\[(\d+)\]', card)
        s.add(title=link.group(1), price=price, barcode=code.group(1) if code else None, url=s.shop.home + html.unescape(link.group(2)))


def warehouse(s: Search) -> None:
    s.source_url = f"https://www.thewarehouse.co.nz/search/updategrid?q={s.quoted()}&start=0&sz=32"
    page = s.get(s.source_url)
    tiles = re.split(r'(?=<div[^>]*\bdata-gtm-product=")', page)[1:]
    total = re.search(r"of\s+([\d,]+)\s+products", page)
    if not tiles and not (total and int(total.group(1).replace(",", "")) == 0):
        raise PageChanged("search page has neither products nor a zero count")
    s.more = bool(total) and int(total.group(1).replace(",", "")) > len(tiles)
    for tile in tiles:
        raw = re.search(r'data-gtm-product="([^"]*)"', tile)
        item = load(html.unescape(raw.group(1)), "product tile")
        link = re.search(r'href="([^"]*/p/[^"]+)"', tile)
        state = re.search(r'data-stock-status="([^"]*)"', tile)
        text = state.group(1).replace("_", " ").lower() if state else ""
        stock = {"in stock": "in_stock", "low stock": "in_stock", "out of stock": "out_of_stock", "find in store": "in_store_only"}.get(text, "unknown")
        s.add(title=item.get("name"), brand=item.get("brand"), price=money(item.get("price")), regular=money(item.get("productThenPrice")), barcode=item.get("productEAN"),
              stock=stock, stock_text=text or None, categories=str(item.get("category") or "").split("/"), seller="marketplace seller" if item.get("marketplaceProduct") else None,
              url=urllib.parse.urljoin(s.shop.home, html.unescape(link.group(1))) if link else s.source_url)


class Shop:
    def __init__(self, key: str, name: str, kinds: set[str], home: str, read: Callable[[Search], None], *, barcodes: bool = False) -> None:
        self.key, self.name, self.kinds, self.home, self.read, self.barcodes = key, name, kinds, home, read, barcodes


SHOPS = [
    Shop("petdirect", "Petdirect", {"pet"}, "https://petdirect.co.nz", petdirect),
    Shop("petstock", "Petstock", {"pet"}, "https://www.petstock.co.nz", petstock),
    Shop("animates", "Animates", {"pet"}, "https://www.animates.co.nz", animates),
    Shop("petcentral", "Pet Central", {"pet"}, "https://petcentral.co.nz", shopify, barcodes=True),
    Shop("babyfactory", "Baby Factory", {"baby"}, "https://www.babyfactory.co.nz", babyfactory),
    Shop("babycity", "babycity", {"baby"}, "https://www.babycity.co.nz", babycity, barcodes=True),
    Shop("babyonthemove", "Baby On The Move", {"baby"}, "https://babyonthemove.co.nz", shopify, barcodes=True),
    Shop("naturebaby", "Nature Baby", {"baby"}, "https://www.naturebaby.co.nz", shopify, barcodes=True),
    Shop("warehouse", "The Warehouse", {"pet", "baby"}, "https://www.thewarehouse.co.nz", warehouse, barcodes=True),
]
# Named in every answer so nobody reads the comparison as the whole market.
NOT_COVERED = [
    {"shop": "Raw Essentials", "reason": "its terms prohibit crawling and scraping; it sells its own brand"},
    {"shop": "Dimples", "reason": "not included; see the dimples-nz skill"},
    {"shop": "Supermarkets and pharmacies", "reason": "not included; see grocer-nz, chemistwarehouse-nz and bargainchemist-nz"},
]
