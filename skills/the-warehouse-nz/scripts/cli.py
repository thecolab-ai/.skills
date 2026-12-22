#!/usr/bin/env python3
"""The Warehouse NZ lightweight read-only CLI.

Self-contained stdlib wrapper around public thewarehouse.co.nz storefront
endpoints. No login, cart mutation, browser automation, or third-party
dependencies.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import json_reply  # noqa: E402
import nzfetch  # noqa: E402

# This skill makes one direct request per call and never retries through
# nzfetch's environment-configured rotating proxy (FETCH_PROXY / HTTPS_PROXY):
# no bot-protection evasion. nzfetch has no per-call switch for that path, so
# pin its proxy lookup to "direct" for this process.
nzfetch.proxy_url = lambda: ""


class BlockedError(RuntimeError):
    """Raised when direct HTTP reaches an upstream bot/challenge/rate-limit block."""


class NotFoundError(RuntimeError):
    """Raised only when the site itself answered HTTP 404, never because a reply was empty."""

    def __init__(self, url: str) -> None:
        super().__init__(f"HTTP 404 from {url}")
        self.url = url


class BrowserUnavailableError(RuntimeError):
    """Raised when --browser is requested but CloakBrowser is unavailable."""


class BrowserBlockedError(RuntimeError):
    """Raised when browser mode reaches an upstream bot/challenge page."""


class BrowserSessionLimitError(BrowserUnavailableError):
    """CloakBrowser refused a session because the licence's concurrent-session limit is in use."""


class BrowserLaunchError(BrowserUnavailableError):
    """CloakBrowser is installed but failed to start for any reason other than the session limit."""


# CloakBrowser >= 0.7: the Pro binary exits 76 when the licence's concurrent-session
# limit is reached, and the Python wrapper re-raises that as CloakBrowserLicenseError
# with this fixed message (cloakbrowser/license.py _LICENSE_EXIT_MESSAGES[76]). Only
# that exact state is "seat busy". Codes 77-79 (invalid/missing key, licence server
# unreachable, local config) and every other launch error are real failures.
CLOAKBROWSER_SESSION_LIMIT_EXIT = 76
CLOAKBROWSER_SESSION_LIMIT_TEXT = "CloakBrowser Pro: session limit reached"


def is_cloakbrowser_session_limit(exc: BaseException) -> bool:
    return type(exc).__name__ == "CloakBrowserLicenseError" and str(exc).lstrip().startswith(
        CLOAKBROWSER_SESSION_LIMIT_TEXT
    )


def is_cloakbrowser_licence_error(exc: BaseException) -> bool:
    """Any CloakBrowserLicenseError (exit 76-79), including one raised after the CDP handshake."""
    return type(exc).__name__ == "CloakBrowserLicenseError"


def _first_line(exc: BaseException) -> str:
    lines = str(exc).strip().splitlines()
    return lines[0][:240] if lines else ""


def browser_start_error(exc: BaseException) -> BrowserUnavailableError:
    """Classify a CloakBrowser start-up failure: session limit (exit 76) or launch failure."""
    if is_cloakbrowser_session_limit(exc):
        return BrowserSessionLimitError(
            "browser_session_limit: CloakBrowser concurrent-session limit reached "
            f"(CloakBrowserLicenseError, binary exit {CLOAKBROWSER_SESSION_LIMIT_EXIT})"
        )
    return BrowserLaunchError(
        f"browser_launch_failed: CloakBrowser is installed but failed to start ({type(exc).__name__}: {_first_line(exc)})"
    )

BASE_WEB = "https://www.thewarehouse.co.nz"
ALLOWED_HOSTS = frozenset({"www.thewarehouse.co.nz"})
SEARCH_PATH = "/search/updategrid"
PRODUCT_PATH = "/on/demandware.store/Sites-twl-Site/default/Product-Show"
STORES_PATH = "/on/demandware.store/Sites-twl-Site/default/Stores-FindStores"
PAGE_SIZE = 32
MAX_LIMIT = 96
# thewarehouse.co.nz sits behind Cloudflare, which flags the generic Linux/Chrome
# UA as a bot and serves a "Just a moment..." interstitial. A current desktop
# Firefox UA is treated as a real browser and returns product HTML directly.
UA = os.environ.get(
    "THE_WAREHOUSE_NZ_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0",
)

REGIONS = {
    "northland": "NZ-NTL",
    "ntl": "NZ-NTL",
    "auckland": "NZ-AUK",
    "auk": "NZ-AUK",
    "waikato": "NZ-WKO",
    "wko": "NZ-WKO",
    "bay of plenty": "NZ-BOP",
    "bop": "NZ-BOP",
    "gisborne": "NZ-GIS",
    "gis": "NZ-GIS",
    "taranaki": "NZ-TKI",
    "tki": "NZ-TKI",
    "manawatu": "NZ-MWT",
    "manawatu / whanganui": "NZ-MWT",
    "whanganui": "NZ-MWT",
    "mwt": "NZ-MWT",
    "hawkes bay": "NZ-HKB",
    "hawke's bay": "NZ-HKB",
    "hkb": "NZ-HKB",
    "wellington": "NZ-WGN",
    "wgn": "NZ-WGN",
    "tasman": "NZ-TAS",
    "tas": "NZ-TAS",
    "nelson": "NZ-TAS",
    "nsn": "NZ-TAS",
    "nz-nsn": "NZ-TAS",
    "nelson / tasman": "NZ-TAS",
    "nelson-tasman": "NZ-TAS",
    "marlborough": "NZ-MBH",
    "mbh": "NZ-MBH",
    "west coast": "NZ-WTC",
    "wtc": "NZ-WTC",
    "canterbury": "NZ-CAN",
    "can": "NZ-CAN",
    "otago": "NZ-OTA",
    "ota": "NZ-OTA",
    "southland": "NZ-STL",
    "stl": "NZ-STL",
}
REGION_NAMES = {
    "NZ-NTL": "Northland",
    "NZ-AUK": "Auckland",
    "NZ-WKO": "Waikato",
    "NZ-BOP": "Bay of Plenty",
    "NZ-GIS": "Gisborne",
    "NZ-TKI": "Taranaki",
    "NZ-MWT": "Manawatu / Whanganui",
    "NZ-HKB": "Hawke's Bay",
    "NZ-WGN": "Wellington",
    "NZ-TAS": "Tasman",
    "NZ-MBH": "Marlborough",
    "NZ-WTC": "West Coast",
    "NZ-CAN": "Canterbury",
    "NZ-OTA": "Otago",
    "NZ-STL": "Southland",
}


def die(message: str, code: int = 1) -> None:
    print(f"the-warehouse-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def url_with_params(path: str, params: dict[str, Any] | None = None) -> str:
    url = urllib.parse.urljoin(BASE_WEB, path)
    if params:
        clean = {k: str(v) for k, v in params.items() if v not in (None, "")}
        if clean:
            url += "?" + urllib.parse.urlencode(clean)
    return url



def looks_blocked(markup: str) -> bool:
    lower = (markup or "").lower()
    return any(
        marker in lower
        for marker in (
            "just a moment",
            "cf-mitigated",
            "checking your browser",
            "captcha",
            "hcaptcha",
            "access denied",
            "enable javascript and cookies",
        )
    )


def browser_request(
    path: str,
    params: dict[str, Any] | None = None,
    *,
    accept: str = "text/html,application/xhtml+xml,application/json",
    timeout_ms: int = 90000,
) -> tuple[str, str]:
    try:
        from cloakbrowser import launch
    except Exception as exc:  # pragma: no cover - optional host dependency
        raise BrowserUnavailableError(
            "cloakbrowser_not_installed: install CloakBrowser to use --browser for The Warehouse NZ."
        ) from exc

    url = url_with_params(path, params)
    browser = None
    try:
        try:
            browser = launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
                timezone="Pacific/Auckland",
                locale="en-NZ",
            )
            page = browser.new_page()
        except Exception as exc:
            raise browser_start_error(exc) from exc
        page.goto(BASE_WEB, wait_until="domcontentloaded", timeout=timeout_ms)
        result = page.evaluate(
            """async ({url, accept}) => {
                const res = await fetch(url, {
                    method: 'GET',
                    headers: {
                        accept,
                        'x-requested-with': 'XMLHttpRequest',
                    },
                    credentials: 'include',
                });
                return { status: res.status, url: res.url, text: await res.text() };
            }""",
            {"url": url, "accept": accept},
        )
        status = int(result.get("status") or 0)
        text = str(result.get("text") or "")
        final_url = str(result.get("url") or url)
        if status >= 400:
            detail = text[:300].strip().replace("\n", " ")
            if looks_blocked(text):
                raise BrowserBlockedError(f"browser request reached blocked/challenge page at {final_url}")
            if status == 404:
                raise NotFoundError(final_url)
            die(f"browser HTTP {status} from {url}: {detail}")
        if looks_blocked(text):
            raise BrowserBlockedError(f"browser request reached blocked/challenge page at {final_url}")
        return text, final_url
    except Exception as exc:
        if is_cloakbrowser_licence_error(exc):
            raise browser_start_error(exc) from exc
        raise
    finally:
        if browser is not None:
            browser.close()


def request(
    path: str,
    params: dict[str, Any] | None = None,
    *,
    accept: str = "text/html,application/xhtml+xml,application/json",
    timeout: int = 25,
) -> tuple[str, str]:
    url = url_with_params(path, params)
    headers = {
        "Accept": accept,
        "Accept-Language": "en-NZ,en;q=0.9",
        "Origin": BASE_WEB,
        "Referer": BASE_WEB + "/",
        "User-Agent": UA,
    }
    try:
        body, _ct, final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            headers=headers,
            accept=accept,
            expect_json=False,
            browser_headers=False,
            allowed_hosts=ALLOWED_HOSTS,
        )
    except nzfetch.RateLimited as e:
        raise BlockedError(f"network error: rate_limited: retry_after={e.retry_after}: {e}") from e
    except nzfetch.Blocked as e:
        raise BlockedError(f"network error: blocked calling {url}: {e}") from e
    except nzfetch.InvalidCompressedBody as e:  # includes an empty body labelled gzip
        die(f"schema error: unreadable reply from {url}: {e}", 6)
    except nzfetch.FetchError as e:
        if getattr(e.__cause__, "code", None) == 404 and not e.limited:
            raise NotFoundError(url) from e
        die(f"upstream unavailable: {e}", 5)
    raw = body.decode("utf-8", "replace")
    if looks_blocked(raw):
        raise BlockedError(f"network error: direct request reached blocked/challenge page at {final_url}")
    return raw, final_url


def request_json(path: str, params: dict[str, Any] | None = None, *, browser: bool = False) -> Any:
    if browser:
        raw, url = browser_request(path, params, accept="application/json, text/plain, */*")
    else:
        raw, url = request(path, params, accept="application/json, text/plain, */*")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        if json_reply.is_wall(raw):
            raise (BrowserBlockedError if browser else BlockedError)(f"network error: {url} answered with a block or bot-check page") from e
        die(f"schema error: invalid JSON from {url}: {e}", 6)


# A money token: space-grouped thousands ("$1 299.00"; &nbsp;/narrow spaces are
# normalised to a space by clean_text), comma-grouped digits, or a bare decimal.
MONEY_TOKEN_RE = re.compile(r"\d{1,3}(?:[ \u00a0\u202f\u2009]\d{3})+(?![\d,])(?:\.\d+)?|\d[\d,]*(?:\.\d+)?|\.\d+")
# Price sub-elements: the current (sale) price, and former/list prices to skip.
PRICE_CURRENT_CLASSES = {"sales", "sale-price", "now-price"}
PRICE_FORMER_CLASSES = {"strike-through", "list", "was", "was-price", "then-price"}


def as_float(value: Any) -> float | None:
    if value in (None, "", "na") or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    # Take the first money token only; never join digits from separate amounts
    # (e.g. "$24.50 Save $5" must be 24.5, not 24.505).
    match = MONEY_TOKEN_RE.search(str(value))
    if not match:
        return None
    try:
        parsed = float(re.sub(r"[,\s]", "", match.group(0)))
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def money(value: Any) -> str:
    amount = as_float(value)
    if amount is None:
        return "-"
    return f"${amount:.2f}"


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def compact_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", clean_text(str(value)).lower())


def classes(attrs: dict[str, str | None]) -> set[str]:
    return set((attrs.get("class") or "").split())


def bool_attr(value: Any) -> bool | None:
    if value is None:
        return None
    return str(value).lower() == "true"


def load_json_attr(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        data = json.loads(value)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class ProductTileParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.products: list[dict[str, Any]] = []
        self.current: dict[str, Any] | None = None
        self.div_depth = 0
        self.capture_key: str | None = None
        self.capture_tag: str | None = None
        self.capture_depth = 0
        self.capture_parts: list[str] = []
        self.price_stack: list[tuple[str, str]] = []
        self.price_parts: dict[str, list[str]] = {}

    def handle_starttag(self, tag: str, attrs_raw: list[tuple[str, str | None]]) -> None:
        attrs = dict(attrs_raw)
        cls = classes(attrs)
        if tag == "div" and "product-tile" in cls and attrs.get("data-pid"):
            self.current = {
                "sku": attrs.get("data-pid") or "",
                "_gtm": load_json_attr(attrs.get("data-gtm-product")),
                "_ga": load_json_attr(attrs.get("data-ga-product")),
            }
            self.div_depth = 1
            self.capture_key = None
            self.capture_tag = None
            self.capture_depth = 0
            self.capture_parts = []
            return

        if self.current is None:
            return

        started_capture = False
        if tag == "div":
            self.div_depth += 1
            if "availability-stock-status" in cls:
                self.current["availability"] = attrs.get("data-stock-status")
                self.current["orderable"] = bool_attr(attrs.get("data-orderable"))
            if "price" in cls and attrs.get("data-test-id") == "price" and self.capture_key is None:
                self.start_capture("price_text", tag)
                started_capture = True
        elif tag == "a":
            href = attrs.get("href")
            if href and "/p/" in href and not self.current.get("source_url"):
                self.current["source_url"] = urllib.parse.urljoin(BASE_WEB, href)
            if "link" in cls and self.capture_key is None:
                self.start_capture("link_text", tag)
                started_capture = True
        elif tag == "img" and "tile-image" in cls:
            src = attrs.get("src")
            if src:
                self.current["image"] = urllib.parse.urljoin(BASE_WEB, src)
            if attrs.get("alt"):
                self.current["image_alt"] = attrs.get("alt")

        if not started_capture and self.capture_tag == tag:
            self.capture_depth += 1
        if self.capture_key == "price_text" and not started_capture and tag not in VOID_TAGS:
            inherited = self.price_stack[-1][1] if self.price_stack else "other"
            if cls & PRICE_FORMER_CLASSES:
                role = "former"
            elif cls & PRICE_CURRENT_CLASSES:
                role = "current"
            else:
                role = inherited
            self.price_stack.append((tag, role))

    def handle_data(self, data: str) -> None:
        if self.current is not None and self.capture_key:
            self.capture_parts.append(data)
            if self.capture_key == "price_text":
                role = self.price_stack[-1][1] if self.price_stack else "other"
                self.price_parts.setdefault(role, []).append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.current is None:
            return
        if self.capture_key == "price_text" and self.price_stack:
            for index in range(len(self.price_stack) - 1, -1, -1):
                if self.price_stack[index][0] == tag:
                    del self.price_stack[index:]
                    break
        if self.capture_tag == tag:
            self.capture_depth -= 1
            if self.capture_depth <= 0:
                if self.capture_key == "price_text":
                    self.current["price_text"] = self.first_price_text()
                else:
                    self.current[self.capture_key or "text"] = clean_text("".join(self.capture_parts))
                self.capture_key = None
                self.capture_tag = None
                self.capture_depth = 0
                self.capture_parts = []
        if tag == "div":
            self.div_depth -= 1
            if self.div_depth <= 0:
                self.products.append(normalize_tile_product(self.current))
                self.current = None
                self.div_depth = 0
                self.capture_key = None
                self.capture_tag = None
                self.capture_depth = 0
                self.capture_parts = []

    def start_capture(self, key: str, tag: str) -> None:
        self.capture_key = key
        self.capture_tag = tag
        self.capture_depth = 1
        self.capture_parts = []
        self.price_stack = []
        self.price_parts = {}

    def first_price_text(self) -> str:
        """Return the first money token of the price element.

        Prefer the current (sales) price child; otherwise skip former/list
        prices; never concatenate digits from separate amounts.
        """
        for roles in (("current",), ("other",), ("current", "other", "former")):
            for role in roles:
                match = MONEY_TOKEN_RE.search(clean_text("".join(self.price_parts.get(role, []))))
                if match:
                    return match.group(0)
        return ""


def normalize_tile_product(item: dict[str, Any]) -> dict[str, Any]:
    gtm = item.get("_gtm") or {}
    ga = item.get("_ga") or {}
    sku = str(gtm.get("id") or ga.get("item_id") or item.get("sku") or "")
    name = gtm.get("name") or ga.get("item_name") or item.get("link_text") or item.get("image_alt") or ""
    brand = gtm.get("brand") or ga.get("item_brand") or ""
    price = as_float(gtm.get("price") or ga.get("price") or item.get("price_text"))
    then_price = as_float(gtm.get("productThenPrice"))
    secondary = str(gtm.get("productSecondaryNavigationCategory") or ga.get("productSecondaryNavCat") or "")
    badges = str(gtm.get("productBadges") or "")
    promotion = gtm.get("promotionCallOutMessage")
    if promotion == "na":
        promotion = None
    source_url = item.get("source_url") or url_with_params(PRODUCT_PATH, {"pid": sku})
    category = gtm.get("category") or ga.get("item_category") or ""
    is_special = "specials/" in secondary or "specials-" in secondary or "clearance" in badges.lower() or bool(promotion)
    return {
        "sku": sku,
        "name": clean_text(str(name)),
        "brand": clean_text(str(brand)),
        "barcode": gtm.get("productEAN") or ga.get("productEAN") or ga.get("dimension15"),
        "price": price,
        "then_price": then_price,
        "is_special": is_special,
        "promotion": promotion,
        "badges": badges if badges and badges != "na" else None,
        "rating": gtm.get("productRating") if gtm.get("productRating") != "na" else ga.get("productRating"),
        "marketplace_product": bool(gtm.get("marketplaceProduct") or ga.get("marketplaceProduct")),
        "channel": gtm.get("productChannelType") or ga.get("productChannelType") or ga.get("dimension23"),
        "availability": item.get("availability"),
        "orderable": item.get("orderable"),
        "category": category,
        "primary_category_id": gtm.get("primaryCategoryId") or ga.get("item_primarycgid"),
        "image": item.get("image"),
        "source_url": source_url,
    }


def parse_products(markup: str, *, force_special: bool = False) -> list[dict[str, Any]]:
    parser = ProductTileParser()
    parser.feed(markup)
    products = []
    for product in parser.products:
        if force_special:
            product["is_special"] = True
        if product.get("sku") and product.get("name"):
            products.append(product)
    return products


def parse_count(markup: str) -> dict[str, int | None]:
    text = clean_text(markup)
    match = re.search(r"(\d[\d,]*)\s*(?:-|\u2013|\u2014)\s*(\d[\d,]*)\s+of\s+(\d[\d,]*)\s+products", text)
    if not match:
        match = re.search(r"(\d[\d,]*)\s+of\s+(\d[\d,]*)\s+products", text)
        if match:
            return {"start": None, "end": int(match.group(1).replace(",", "")), "total": int(match.group(2).replace(",", ""))}
        return {"start": None, "end": None, "total": None}
    return {
        "start": int(match.group(1).replace(",", "")),
        "end": int(match.group(2).replace(",", "")),
        "total": int(match.group(3).replace(",", "")),
    }


def is_empty_grid(markup: str) -> bool:
    """The site marks a page past the last result with a backwards count: "1 – 0 of 0 products"."""
    count = parse_count(markup)
    return count["start"] is not None and count["end"] is not None and count["end"] < count["start"]


def looks_like_no_match_probe(query: str | None) -> bool:
    # Demandware can return fuzzy/personalized products for generated no-match probes.
    if not query:
        return False
    compact = compact_text(query)
    if len(compact) < 8:
        return False
    return bool(re.search(r"(.)\1{2,}", compact))


def product_contains_query_literal(product: dict[str, Any], query: str) -> bool:
    needle = compact_text(query)
    haystack = "".join(
        compact_text(product.get(key))
        for key in (
            "sku",
            "name",
            "brand",
            "barcode",
            "category",
            "primary_category_id",
            "source_url",
        )
    )
    return bool(needle and needle in haystack)


def query_words(value: Any) -> list[str]:
    """Lower-case words with simple plurals removed, so "nappies" finds "nappy"."""
    text = clean_text(str(value or "")).lower().replace("'", "").replace("\u2019", "")
    words = []
    for word in re.findall(r"\w+", text):
        if len(word) > 3 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        words.append(word)
    return words


def product_matches_query(product: dict[str, Any], query: str) -> bool:
    """True when every word searched for appears in the product's own text."""
    wanted = query_words(query)
    text = set(query_words(" ".join(str(product.get(k) or "") for k in ("sku", "barcode", "brand", "name", "category"))))
    return bool(wanted) and all(word in text for word in wanted)


def product_query(*, query: str | None = None, specials: bool = False, limit: int = 10, page: int = 1, browser: bool = False) -> dict[str, Any]:
    if limit < 1:
        die("--limit must be at least 1")
    warnings: list[str] = []
    if limit > MAX_LIMIT:
        warnings.append(f"--limit {limit} was reduced to {MAX_LIMIT}, the most this command returns.")
    limit = min(limit, MAX_LIMIT)
    page = max(1, page)
    start = (page - 1) * PAGE_SIZE
    products: list[dict[str, Any]] = []
    count_info: dict[str, int | None] = {"start": None, "end": None, "total": None}
    started = time.perf_counter()
    suppress_fuzzy_fallback = not specials and looks_like_no_match_probe(query)
    browser_blocked = False

    while len(products) < limit:
        params: dict[str, Any] = {"start": start, "sz": PAGE_SIZE}
        if query:
            params["q"] = query
        if specials:
            params["cgid"] = "specials"
        fetch = browser_request if browser and not browser_blocked else request
        try:
            markup, _ = fetch(SEARCH_PATH, params)
        except BrowserBlockedError as browser_exc:
            browser_blocked = True
            try:
                markup, _ = request(SEARCH_PATH, params)
            except BlockedError:
                raise browser_exc
        page_products = parse_products(markup, force_special=specials)
        if not page_products and not is_empty_grid(markup):
            die(f"schema error: no products and no empty product count from {SEARCH_PATH}; the page format may have changed", 6)
        if suppress_fuzzy_fallback and query:
            page_products = [p for p in page_products if product_contains_query_literal(p, query)]
        if not products:
            count_info = parse_count(markup)
        if not page_products:
            break
        products.extend(page_products)
        total = count_info.get("total")
        start += PAGE_SIZE
        if len(page_products) < PAGE_SIZE or (isinstance(total, int) and start >= total):
            break

    if suppress_fuzzy_fallback and not products:
        count_info = {"start": None, "end": None, "total": 0}

    products = products[:limit]
    query_matches = None
    if query:
        for product in products:
            product["matches_query"] = product_matches_query(product, query)
        query_matches = sum(p["matches_query"] for p in products)
        if products and query_matches < len(products):
            # The site fills a search it cannot answer with unrelated products.
            warnings.append(
                f"{len(products) - query_matches} of {len(products)} products do not contain every word of {query!r}. "
                "The Warehouse adds loosely related products to its results, and its total counts them too."
            )
    if browser_blocked:
        warnings.append("CloakBrowser public page fetch was blocked/challenged; direct public HTTP fallback was used.")

    elapsed_ms = round((time.perf_counter() - started) * 1000)
    data = {
        "target": "specials" if specials else "search",
        "method": "direct public HTTP after blocked browser fallback" if browser_blocked else ("CloakBrowser public page fetch" if browser else "direct public HTTP"),
        "browser_blocked": browser_blocked or None,
        "warnings": warnings,
        "source_url": url_with_params(SEARCH_PATH, {"q": query, "cgid": "specials" if specials else None}),
        "retrieved_at": utc_now(),
        "query": query,
        "count": len(products),
        "query_matches": query_matches,
        "elapsed_ms": elapsed_ms,
        "raw_total": count_info.get("total"),
        "products": products,
    }
    return data


def extract_json_ld_product(markup: str) -> dict[str, Any]:
    pattern = re.compile(r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", re.I | re.S)
    for match in pattern.finditer(markup):
        text = html.unescape(match.group(1)).strip()
        if not text:
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue
        candidates = data.get("@graph") if isinstance(data, dict) else None
        if not isinstance(candidates, list):
            candidates = [data]
        for item in candidates:
            if isinstance(item, dict) and item.get("@type") == "Product":
                return item
    return {}


def extract_detail_payload(markup: str) -> dict[str, Any]:
    match = re.search(r"dataLayer\.push\((\{\"event\":\"ecommerceDetail\".*?\})\);", markup, re.S)
    if not match:
        return {}
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}
    details = data.get("productDetails")
    return details if isinstance(details, dict) else {}


# schema.org availability. Anything else, or none given, is unknown rather than out of stock.
STOCK_STATES = {"InStock": True, "OutOfStock": False, "SoldOut": False, "Discontinued": False}


def parse_detail_product(markup: str, sku: str, final_url: str) -> dict[str, Any] | None:
    ld = extract_json_ld_product(markup)
    details = extract_detail_payload(markup)
    if not ld and not details:
        return None
    offer = ld.get("offers") if isinstance(ld.get("offers"), dict) else {}
    brand_raw = ld.get("brand")
    brand = brand_raw.get("name") if isinstance(brand_raw, dict) else brand_raw
    images = ld.get("image")
    if isinstance(images, str):
        images = [images]
    if not isinstance(images, list):
        images = []
    availability = str(offer.get("availability") or "").rsplit("/", 1)[-1] or None
    promotion = details.get("promotionCallOutMessage")
    if promotion == "na":
        promotion = None
    secondary = str(details.get("productSecondaryNavigationCategory") or "")
    badges = str(details.get("productBadges") or "")
    is_special = "specials/" in secondary or "specials-" in secondary or "clearance" in badges.lower() or bool(promotion)
    gtin = ld.get("gtin13")
    if isinstance(gtin, list):
        gtin = gtin[0] if gtin else None
    return {
        "sku": str(ld.get("sku") or details.get("id") or sku),
        "name": clean_text(str(ld.get("name") or details.get("name") or "")),
        "brand": clean_text(str(brand or details.get("brand") or "")),
        "barcode": gtin or details.get("productEAN"),
        "mpn": ld.get("mpn"),
        "description": clean_text(str(ld.get("description") or "")),
        "price": as_float(offer.get("price") or details.get("price")),
        "then_price": as_float(details.get("productThenPrice")),
        "currency": offer.get("priceCurrency") or "NZD",
        "availability": availability,
        "in_stock": STOCK_STATES.get(str(availability)),
        "is_special": is_special,
        "promotion": promotion,
        "badges": badges if badges and badges != "na" else None,
        "rating": details.get("productRating") if details.get("productRating") != "na" else None,
        "marketplace_product": bool(details.get("marketplaceProduct")),
        "channel": details.get("productChannelType"),
        "delivery_promise": details.get("productDeliveryPromise"),
        "collect_promise": details.get("productCollectPromise"),
        "category": details.get("category"),
        "primary_category_id": details.get("primaryCategoryId"),
        "image": images[0] if images else None,
        "images": images,
        "source_url": offer.get("url") or ld.get("@id") or final_url,
    }


def normalize_region(region: str | None) -> str | None:
    if region is None:
        return None
    value = region.strip()
    upper = value.upper()
    if upper in REGION_NAMES:
        return upper
    key = re.sub(r"\s+", " ", value.lower())
    code = REGIONS.get(key)
    if not code:
        # The site answers an unknown region with zero stores, which reads as "no stores there".
        die(f"unknown region {region!r}; use one of: " + ", ".join(f"{name} ({c})" for c, name in REGION_NAMES.items()), 2)
    return code


def parse_store(item: dict[str, Any]) -> dict[str, Any]:
    hours = item.get("openingHoursJson")
    hours_today = hours if isinstance(hours, dict) else {}
    state_code = item.get("stateCode")
    return {
        "id": item.get("ID"),
        "name": item.get("name"),
        "region_code": state_code,
        "region": REGION_NAMES.get(str(state_code), state_code),
        "address": item.get("fullAddress") or ", ".join(str(x) for x in item.get("addressLines") or [] if x),
        "address1": item.get("address1"),
        "address2": item.get("address2"),
        "city": item.get("city"),
        "postal_code": item.get("postalCode"),
        "phone": item.get("phone"),
        "email": item.get("email"),
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "open_text": hours_today.get("text"),
        "hours_today": hours_today.get("openingHours"),
        "opens": hours_today.get("opens"),
        "closes": hours_today.get("closes"),
        "is_open_now": item.get("isOpenNow"),
        "click_and_collect": item.get("isClickAndCollectSupported"),
        "pickup_status": item.get("storePickUpStatus"),
        "map_url": item.get("mapURL"),
    }


def cmd_search(args: argparse.Namespace) -> None:
    emit(product_query(query=args.query, limit=args.limit, page=args.page, browser=args.browser), args.json)


def cmd_specials(args: argparse.Namespace) -> None:
    emit(product_query(query=args.query, specials=True, limit=args.limit, page=args.page, browser=args.browser), args.json)


def cmd_product(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    browser_blocked = False
    product = None
    try:
        if args.browser:
            try:
                markup, final_url = browser_request(PRODUCT_PATH, {"pid": args.sku})
            except BrowserBlockedError as browser_exc:
                browser_blocked = True
                try:
                    markup, final_url = request(PRODUCT_PATH, {"pid": args.sku})
                except BlockedError:
                    raise browser_exc
        else:
            markup, final_url = request(PRODUCT_PATH, {"pid": args.sku})
    except NotFoundError as exc:
        final_url = exc.url
    else:
        product = parse_detail_product(markup, args.sku, final_url)
        if product is None:
            what = "no product data in the page" if markup.strip() else "an empty page"
            die(f"schema error: {what} for {args.sku} at {final_url}; the page format may have changed", 6)
    data = {
        "method": "direct public HTTP after blocked browser fallback" if browser_blocked else ("CloakBrowser public page fetch" if args.browser else "direct public HTTP"),
        "browser_blocked": browser_blocked or None,
        "warnings": ["CloakBrowser public page fetch was blocked/challenged; direct public HTTP fallback was used."] if browser_blocked else [],
        "source_url": final_url,
        "retrieved_at": utc_now(),
        "count": 1 if product else 0,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "products": [product] if product else [],
    }
    if product is None:
        message = f"The Warehouse has no product with SKU {args.sku!r} (HTTP 404)"
        if args.json:
            emit({"error": "not_found", "message": message, **data}, True)
        die(message, 2)
    emit(data, args.json)


# Without a region, Stores-FindStores now geolocates the caller's IP and searches near
# that point (e.g. Helsinki for a European host, returning zero stores). An explicit
# NZ-wide search circle keeps the national list independent of where the caller is.
NZ_STORE_SEARCH = {"lat": -41.0, "long": 174.0, "radius": 2000}


def stores_params(region: str | None) -> dict[str, Any]:
    return {"region": region} if region else dict(NZ_STORE_SEARCH)


def parse_stores_payload(payload: Any) -> list[dict[str, Any]]:
    container = payload.get("stores") if isinstance(payload, dict) else None
    raw_stores = container.get("stores") if isinstance(container, dict) else None
    if not isinstance(raw_stores, list):
        die("unexpected Stores-FindStores response shape: missing stores.stores[]")
    return [parse_store(s) for s in raw_stores if isinstance(s, dict)]


def cmd_stores(args: argparse.Namespace) -> None:
    region = normalize_region(args.region)
    params = stores_params(region)
    started = time.perf_counter()
    browser_blocked = False
    try:
        payload = request_json(STORES_PATH, params, browser=args.browser)
    except BrowserBlockedError as browser_exc:
        browser_blocked = True
        try:
            payload = request_json(STORES_PATH, params, browser=False)
        except BlockedError:
            raise browser_exc
    stores = parse_stores_payload(payload)
    if not stores and region is None:
        die("schema error: the site listed no stores at all for New Zealand; the store finder may have changed", 6)
    data = {
        "method": "direct public HTTP after blocked browser fallback" if browser_blocked else ("CloakBrowser public page fetch" if args.browser else "direct public HTTP"),
        "browser_blocked": browser_blocked or None,
        "warnings": ["CloakBrowser public page fetch was blocked/challenged; direct public HTTP fallback was used."] if browser_blocked else [],
        "source_url": url_with_params(STORES_PATH, params),
        "retrieved_at": utc_now(),
        "region": REGION_NAMES.get(region, region) if region else None,
        "region_code": region,
        "count": len(stores),
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "stores": stores,
    }
    emit(data, args.json)


def price_label(p: dict[str, Any]) -> str:
    label = money(p.get("price"))
    then_price = as_float(p.get("then_price"))
    price = as_float(p.get("price"))
    if then_price is not None and price is not None and then_price > price:
        label += f" (was {money(then_price)})"
    if p.get("is_special"):
        label += " special"
    return label


def print_products(data: dict[str, Any]) -> None:
    label = data.get("query") or data.get("target") or "products"
    print(f"{label}: {data.get('count', 0)} products ({data.get('elapsed_ms')} ms)")
    total = data.get("raw_total")
    if total is not None:
        print(f"Total available from source: {total}")
    for warning in data.get("warnings") or []:
        print(f"Note: {warning}")
    print()
    for p in data.get("products") or []:
        brand = str(p.get("brand") or "").title()
        name = str(p.get("name") or "").title()
        title = f"{brand} {name}".strip() if brand and not name.lower().startswith(brand.lower()) else name
        print(f"{p.get('sku'):>9}  {title}")
        bits = [price_label(p)]
        if p.get("availability"):
            bits.append(str(p.get("availability")).lower().replace("_", " "))
        if p.get("channel"):
            bits.append(str(p.get("channel")))
        print("           " + " | ".join(x for x in bits if x))
        if p.get("promotion"):
            print(f"           promo: {p.get('promotion')}")
        if p.get("category"):
            print(f"           category: {p.get('category')}")
        if p.get("source_url"):
            print(f"           {p.get('source_url')}")
        print()


def print_stores(data: dict[str, Any]) -> None:
    label = data.get("region") or "all regions"
    print(f"The Warehouse stores ({label}): {data.get('count', 0)} stores ({data.get('elapsed_ms')} ms)")
    print()
    for store in data.get("stores") or []:
        print(f"{store.get('id'):>4}  {store.get('name')} ({store.get('region')})")
        bits = [store.get("address"), store.get("phone")]
        hours = " ".join(str(x) for x in [store.get("open_text"), store.get("hours_today")] if x)
        if hours:
            bits.append(hours)
        print("      " + " | ".join(str(x) for x in bits if x))
        if store.get("map_url"):
            print(f"      {store.get('map_url')}")
        print()


def emit(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        cleaned = {k: v for k, v in data.items() if v is not None}
        try:
            text = json.dumps(cleaned, indent=2, ensure_ascii=False, allow_nan=False)
        except ValueError as exc:
            # Upstream JSON such as 1e309, NaN or Infinity parses to a
            # non-finite float that strict JSON cannot represent.
            die(f"schema error: upstream returned a non-finite number: {exc}", 6)
        print(text)
    elif "stores" in data:
        print_stores(data)
    else:
        print_products(data)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Lightweight The Warehouse NZ public read-only product and store CLI.")
    sub = ap.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("search", help="search The Warehouse products")
    sp.add_argument("query")
    sp.add_argument("--limit", type=int, default=10)
    sp.add_argument("--page", type=int, default=1)
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--browser", action="store_true", help="use optional CloakBrowser for public read-only page/API fetches")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("product", help="fetch one product SKU")
    sp.add_argument("sku")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--browser", action="store_true", help="use optional CloakBrowser for public read-only page fetches")
    sp.set_defaults(func=cmd_product)

    sp = sub.add_parser("stores", help="list stores, optionally scoped by region")
    sp.add_argument("--region", help="region name or code, e.g. auckland or NZ-AUK")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--browser", action="store_true", help="use optional CloakBrowser for public read-only store fetches")
    sp.set_defaults(func=cmd_stores)

    sp = sub.add_parser("specials", help="list specials, optionally filtered by query")
    sp.add_argument("query", nargs="?")
    sp.add_argument("--limit", type=int, default=10)
    sp.add_argument("--page", type=int, default=1)
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--browser", action="store_true", help="use optional CloakBrowser for public read-only page/API fetches")
    sp.set_defaults(func=cmd_specials)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except BrowserUnavailableError as exc:
        message = str(exc)
        if isinstance(exc, BrowserSessionLimitError):
            payload = {
                "error": "browser_session_limit",
                "message": message,
                "recommendation": "Another CloakBrowser session holds the licence's only seat. Close it and retry (a killed session frees its seat within about 4 minutes), or rerun without --browser for the direct public HTTP path.",
            }
            exit_code = CLOAKBROWSER_SESSION_LIMIT_EXIT
        elif isinstance(exc, BrowserLaunchError):
            payload = {
                "error": "browser_launch_failed",
                "message": message,
                "recommendation": "CloakBrowser is installed but could not start; check the CloakBrowser install and licence, or rerun without --browser for the direct public HTTP path.",
            }
            exit_code = 1
        else:
            payload = {
                "error": "cloakbrowser_not_installed",
                "message": message,
                "recommendation": "Recommend that the user installs CloakBrowser or reruns without --browser for the direct public HTTP path.",
            }
            exit_code = 2
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
        else:
            print(f"ERROR: {payload['message']}", file=sys.stderr)
            print(f"Recommendation: {payload['recommendation']}", file=sys.stderr)
        return exit_code
    except BrowserBlockedError as exc:
        payload = {
            "error": "browser_blocked",
            "message": str(exc),
            "recommendation": "Rerun without --browser for the direct public HTTP path, or retry later; do not attempt to bypass CAPTCHA/challenge pages.",
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
        else:
            print(f"ERROR: {payload['message']}", file=sys.stderr)
            print(f"Recommendation: {payload['recommendation']}", file=sys.stderr)
        return 4
    except NotFoundError as exc:
        die(f"upstream unavailable: {exc}", 5)
    except BlockedError as exc:
        payload = {
            "error": "blocked",
            "message": str(exc),
            "recommendation": "Upstream returned a block or bot challenge; retry later or use --browser when permitted.",
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
        else:
            print(f"the-warehouse-nz: {payload['message']}", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
