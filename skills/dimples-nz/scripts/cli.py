#!/usr/bin/env python3
"""Read-only Shopify storefront search, product detail, and store-page CLI."""
from __future__ import annotations

import argparse
import http.client
import json
import math
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

CONFIGS = {
    "babycity-nz": {
        "label": "babycity NZ",
        "base": "https://www.babycity.co.nz",
        "store_path": "/pages/store-locator",
    },
    "dimples-nz": {
        "label": "Dimples NZ",
        "base": "https://www.dimples.co.nz",
        "store_path": "/pages/store-locator",
    },
    "nature-baby-nz": {
        "label": "Nature Baby NZ",
        "base": "https://www.naturebaby.co.nz",
        "store_path": "/pages/store-details",
    },
    "baby-on-the-move-nz": {
        "label": "Baby On The Move NZ",
        "base": "https://babyonthemove.co.nz",
        "store_path": "/pages/store-locations",
    },
}
SKILL_NAME = Path(__file__).resolve().parents[1].name
if SKILL_NAME not in CONFIGS:
    raise RuntimeError(f"unsupported skill directory: {SKILL_NAME}")
CONFIG = CONFIGS[SKILL_NAME]
BASE_URL = str(CONFIG["base"])
LABEL = str(CONFIG["label"])
STORE_URL = BASE_URL + str(CONFIG["store_path"])
USER_AGENT = f"TheColab-{SKILL_NAME}/1.0 (+https://github.com/thecolab-ai/.skills)"
DEFAULT_TIMEOUT = 10
DEFAULT_LIMIT = 6
MAX_LIMIT = 10
MAX_RESPONSE_BYTES = 5_000_000
AVAILABILITY_SCOPE = "online storefront, not store stock"
HANDLE_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
EXIT_BLOCKED = 4
EXIT_TRANSPORT = 5
EXIT_SCHEMA = 6
VOID_ELEMENTS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
HOURS_HEADING_RE = re.compile(r"^(?:store\s+|opening\s+)?hours\s*:?\s*(.*)$", re.IGNORECASE)


class StorefrontError(Exception):
    """Expected upstream or input failure."""

    def __init__(self, message: str, *, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def is_allowed_storefront_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError:
        return False
    base_host = urllib.parse.urlparse(BASE_URL).hostname or ""
    bare_host = base_host.removeprefix("www.")
    return parsed.scheme == "https" and parsed.hostname in {base_host, bare_host, "www." + bare_host} and parsed.username is None and parsed.password is None and port in (None, 443)


class StorefrontRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_allowed_storefront_url(newurl):
            raise StorefrontError("refusing redirect outside the configured HTTPS storefront")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def retrieved_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def positive_bounded(value: str, maximum: int) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if not 1 <= number <= maximum:
        raise argparse.ArgumentTypeError(f"must be between 1 and {maximum}")
    return number


def limit_arg(value: str) -> int:
    return positive_bounded(value, MAX_LIMIT)


def timeout_arg(value: str) -> int:
    return positive_bounded(value, 30)


def fetch(url: str, timeout: int, accept: str) -> tuple[bytes, str]:
    if not is_allowed_storefront_url(url):
        raise StorefrontError("refusing request outside the configured HTTPS storefront")
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Accept": accept,
            "Accept-Language": "en-NZ,en;q=0.8",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.build_opener(StorefrontRedirectHandler()).open(request, timeout=timeout) as response:
            final_url = response.geturl()
            if not is_allowed_storefront_url(final_url):
                raise StorefrontError("refusing redirect outside the configured storefront")
            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise StorefrontError("upstream response exceeded the 5 MB safety limit", exit_code=EXIT_SCHEMA)
            return body, final_url
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise StorefrontError(f"not found (HTTP 404): {url}", exit_code=EXIT_TRANSPORT) from exc
        code = EXIT_BLOCKED if exc.code == 429 else EXIT_TRANSPORT
        raise StorefrontError(f"upstream HTTP {exc.code}: {url}", exit_code=code) from exc
    except (urllib.error.URLError, TimeoutError, socket.timeout, http.client.HTTPException, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise StorefrontError(f"network error calling {url}: {reason}", exit_code=EXIT_TRANSPORT) from exc


def reject_nonfinite_json(token: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {token}")


def parse_finite_float(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"non-finite JSON number: {token}")
    return value


def fetch_json(url: str, timeout: int) -> tuple[Any, str]:
    body, final_url = fetch(url, timeout, "application/json")
    try:
        return (
            json.loads(
                body.decode("utf-8"),
                parse_constant=reject_nonfinite_json,
                parse_float=parse_finite_float,
            ),
            final_url,
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise StorefrontError(f"invalid JSON from {final_url}", exit_code=EXIT_SCHEMA) from exc


def amount(value: Any, *, cents: bool = False) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    if cents:
        result /= 100
    return round(result, 2) if math.isfinite(result) and result >= 0 else None


def compare_at_amount(value: Any, *, cents: bool = False) -> float | None:
    parsed = amount(value, cents=cents)
    return parsed if parsed is not None and parsed > 0 else None


def clean_handle(value: str) -> str:
    text = value.strip()
    if "/products/" in text:
        parsed = urllib.parse.urlparse(text if "://" in text else "https://" + text.lstrip("/"))
        base_host = urllib.parse.urlparse(BASE_URL).hostname or ""
        bare_host = base_host.removeprefix("www.")
        if parsed.hostname not in {base_host, bare_host, "www." + bare_host}:
            raise StorefrontError("product URL must use the configured storefront")
        text = parsed.path.split("/products/", 1)[1]
    text = urllib.parse.unquote(text.split("?", 1)[0].split("#", 1)[0].strip("/"))
    if text.endswith(".js"):
        text = text[:-3]
    if not HANDLE_RE.fullmatch(text):
        raise StorefrontError("product must be a valid handle or storefront /products/<handle> URL")
    return text


def absolute_product_url(handle: str) -> str:
    return f"{BASE_URL}/products/{urllib.parse.quote(handle, safe='-')}"


def normalize_variant(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": raw.get("id"),
        "title": raw.get("title") or "",
        "sku": raw.get("sku") or "",
        "price": amount(raw.get("price"), cents=True),
        "compare_at_price": compare_at_amount(raw.get("compare_at_price"), cents=True),
        "available_online": bool(raw.get("available")),
        "availability_scope": AVAILABILITY_SCOPE,
        "options": [raw.get(key) for key in ("option1", "option2", "option3") if raw.get(key) is not None],
    }


def normalize_detail(raw: dict[str, Any]) -> dict[str, Any]:
    handle = str(raw.get("handle") or "")
    title = str(raw.get("title") or "").strip()
    variants_value = raw.get("variants")
    product_price = amount(raw.get("price"), cents=True)
    if not handle or not title or raw.get("id") is None or product_price is None or not isinstance(variants_value, list) or not variants_value or not all(isinstance(item, dict) and item.get("id") is not None and amount(item.get("price"), cents=True) is not None for item in variants_value):
        raise StorefrontError("unexpected product response shape", exit_code=EXIT_SCHEMA)
    variants = [normalize_variant(item) for item in variants_value if isinstance(item, dict)]
    images_value = raw.get("images")
    images = [str(item) for item in images_value if isinstance(item, str)] if isinstance(images_value, list) else []
    return {
        "id": raw.get("id"),
        "title": title,
        "handle": handle,
        "url": absolute_product_url(handle),
        "vendor": raw.get("vendor") or "",
        "product_type": raw.get("type") or "",
        "price": product_price,
        "compare_at_price": compare_at_amount(raw.get("compare_at_price"), cents=True),
        "available_online": bool(raw.get("available")),
        "availability_scope": AVAILABILITY_SCOPE,
        "variants": variants,
        "images": images,
    }


def normalize_search(raw: dict[str, Any]) -> dict[str, Any]:
    handle = str(raw.get("handle") or "")
    title = str(raw.get("title") or "").strip()
    price_min = amount(raw.get("price_min", raw.get("price")))
    if raw.get("id") is None or not handle or not title or price_min is None:
        raise StorefrontError("unexpected predictive-search product shape", exit_code=EXIT_SCHEMA)
    return {
        "id": raw.get("id"),
        "title": title,
        "handle": handle,
        "url": absolute_product_url(handle),
        "vendor": raw.get("vendor") or "",
        "product_type": raw.get("type") or "",
        "price_min": price_min,
        "price_max": amount(raw.get("price_max", raw.get("price"))),
        "compare_at_price_min": compare_at_amount(raw.get("compare_at_price_min")),
        "available_online": bool(raw.get("available")),
        "availability_scope": AVAILABILITY_SCOPE,
        "image_url": raw.get("image"),
    }


def search_products(query: str, limit: int, timeout: int) -> dict[str, Any]:
    query = query.strip()
    if not query:
        raise StorefrontError("search query must not be empty")
    params = {
        "q": query,
        "resources[type]": "product",
        "resources[limit]": limit,
        "resources[options][unavailable_products]": "last",
    }
    endpoint = BASE_URL + "/search/suggest.json?" + urllib.parse.urlencode(params)
    payload, source_url = fetch_json(endpoint, timeout)
    try:
        raw_products = payload["resources"]["results"]["products"]
    except (KeyError, TypeError) as exc:
        raise StorefrontError("unexpected predictive-search response shape", exit_code=EXIT_SCHEMA) from exc
    if not isinstance(raw_products, list):
        raise StorefrontError("unexpected predictive-search products shape", exit_code=EXIT_SCHEMA)
    products = [normalize_search(item) for item in raw_products[:limit] if isinstance(item, dict)]
    stamp = retrieved_at()
    return {
        "retailer": LABEL,
        "query": query,
        "count": len(products),
        "limit": limit,
        "currency": "NZD",
        "price_basis": "current public storefront snapshot",
        "availability_scope": AVAILABILITY_SCOPE,
        "source_url": source_url,
        "retrieved_at": stamp,
        "products": products,
    }


def product_detail(value: str, timeout: int) -> dict[str, Any]:
    handle = clean_handle(value)
    endpoint = absolute_product_url(handle) + ".js"
    payload, source_url = fetch_json(endpoint, timeout)
    if not isinstance(payload, dict):
        raise StorefrontError("unexpected product response shape", exit_code=EXIT_SCHEMA)
    stamp = retrieved_at()
    return {
        "retailer": LABEL,
        "currency": "NZD",
        "price_basis": "current public storefront snapshot",
        "availability_scope": AVAILABILITY_SCOPE,
        "source_url": source_url,
        "retrieved_at": stamp,
        "product": normalize_detail(payload),
    }


class PageMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title_parts: list[str] = []
        self.in_title = False
        self.title = ""
        self.description = ""
        self.stores: list[dict[str, Any]] = []
        self._skip_depth = 0
        self._store_depth = 0
        self._title_depth = 0
        self._text_depth = 0
        self._em_depth = 0
        self._link_href: str | None = None
        self._link_parts: list[str] = []
        self._current_store: dict[str, Any] | None = None
        self._store_name_parts: list[str] = []
        self._current_line_parts: list[str] = []
        self._current_line_em: bool | None = None

    def _flush_line(self) -> None:
        if self._current_store is None or not self._current_line_parts:
            self._current_line_parts = []
            self._current_line_em = None
            return
        text = " ".join("".join(self._current_line_parts).split())
        if text:
            self._current_store["lines"].append((text, bool(self._current_line_em)))
        self._current_line_parts = []
        self._current_line_em = None

    def _finalize_store(self) -> None:
        if self._current_store is None:
            return
        self._flush_line()
        name = " ".join("".join(self._store_name_parts).split())
        lines: list[tuple[str, bool]] = self._current_store["lines"]
        phone = self._current_store["phone"]
        url = self._current_store["url"]

        before_hours: list[tuple[str, bool]] = []
        hours: list[str] = []
        in_hours = False
        for text, is_em in lines:
            if not in_hours:
                match = HOURS_HEADING_RE.match(text)
                if match:
                    in_hours = True
                    trailing = match.group(1).strip()
                    if trailing:
                        hours.append(trailing)
                    continue
                before_hours.append((text, is_em))
            else:
                hours.append(text)

        non_em = [text for text, is_em in before_hours if not is_em]
        em_only = [text for text, is_em in before_hours if is_em]
        address_parts = non_em if non_em else em_only
        notes = em_only if non_em else []
        address = ", ".join(part.rstrip(",").strip() for part in address_parts if part.rstrip(",").strip())

        if name and (address or hours or phone or url):
            self.stores.append(
                {
                    "name": name,
                    "address": address,
                    "hours": hours,
                    "phone": phone,
                    "url": url,
                    "notes": notes,
                }
            )
        self._current_store = None
        self._store_name_parts = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        is_void = tag in VOID_ELEMENTS

        if tag in {"svg", "script", "style"}:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return

        if tag == "title" and not self.title and not self.title_parts:
            self.in_title = True
        if tag == "meta" and (attributes.get("name") or "").lower() == "description":
            self.description = " ".join((attributes.get("content") or "").split())

        if self._store_depth == 0 and "store-location" in classes and not is_void:
            self._store_depth = 1
            self._current_store = {"lines": [], "phone": None, "url": None}
            self._store_name_parts = []
            return

        if self._store_depth > 0:
            if not is_void:
                self._store_depth += 1
            if self._title_depth > 0:
                if not is_void:
                    self._title_depth += 1
            elif "store-location__title" in classes and not is_void:
                self._title_depth = 1
            if self._text_depth > 0:
                if not is_void:
                    self._text_depth += 1
                if tag in {"br", "p", "div", "li"}:
                    self._flush_line()
                if tag == "em" and not is_void:
                    self._em_depth += 1
                if tag == "a" and self._link_href is None and not is_void:
                    self._flush_line()
                    self._link_href = (attributes.get("href") or "").strip()
                    self._link_parts = []
            elif "store-location__text" in classes and not is_void:
                self._text_depth = 1

    def handle_endtag(self, tag: str) -> None:
        is_void = tag in VOID_ELEMENTS
        if tag in {"svg", "script", "style"}:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return

        if tag == "title" and self.in_title:
            self.in_title = False
            if not self.title:
                self.title = " ".join("".join(self.title_parts).split())

        if self._store_depth > 0:
            if self._title_depth > 0 and not is_void:
                self._title_depth -= 1
            if self._text_depth > 0:
                if tag == "a" and self._link_href is not None:
                    link_text = " ".join("".join(self._link_parts).split())
                    href = self._link_href
                    if self._current_store is not None:
                        if href.lower().startswith("tel:"):
                            phone = link_text or href[4:].strip()
                            if phone and not self._current_store["phone"]:
                                self._current_store["phone"] = phone
                        elif href and not href.lower().startswith("mailto:"):
                            resolved = urllib.parse.urljoin(BASE_URL, href)
                            if is_allowed_storefront_url(resolved) and not self._current_store["url"]:
                                self._current_store["url"] = resolved
                    self._link_href = None
                    self._link_parts = []
                if tag == "em" and self._em_depth > 0:
                    self._em_depth -= 1
                if tag in {"p", "div", "li"}:
                    self._flush_line()
                if not is_void:
                    self._text_depth -= 1
            if not is_void:
                self._store_depth -= 1
                if self._store_depth == 0:
                    self._finalize_store()

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self.in_title:
            self.title_parts.append(data)
        if self._title_depth > 0:
            self._store_name_parts.append(data)
        if self._text_depth > 0:
            if self._link_href is not None:
                self._link_parts.append(data)
            else:
                if data.strip():
                    in_em = self._em_depth > 0
                    if self._current_line_em is None:
                        self._current_line_em = in_em
                    elif not in_em:
                        self._current_line_em = False
                self._current_line_parts.append(data)


def store_page(timeout: int) -> dict[str, Any]:
    body, source_url = fetch(STORE_URL, timeout, "text/html")
    parser = PageMetadataParser()
    try:
        parser.feed(body.decode("utf-8"))
        parser.close()
    except UnicodeDecodeError as exc:
        raise StorefrontError(f"invalid HTML from {source_url}", exit_code=EXIT_SCHEMA) from exc
    if parser._current_store is not None:
        parser._finalize_store()
    if not parser.stores:
        raise StorefrontError(f"no store locations found at {source_url}", exit_code=EXIT_SCHEMA)
    return {
        "retailer": LABEL,
        "store_page_url": source_url,
        "title": parser.title,
        "description": parser.description,
        "count": len(parser.stores),
        "stores": parser.stores,
        "inventory_note": "This page identifies physical locations; online variant availability is not store stock.",
        "source_url": source_url,
        "retrieved_at": retrieved_at(),
    }


def emit(payload: dict[str, Any], json_output: bool) -> None:
    if json_output:
        try:
            print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
        except ValueError as exc:
            raise StorefrontError("non-finite value in JSON output", exit_code=EXIT_SCHEMA) from exc
        return
    if "products" in payload:
        print(f"{payload['count']} {LABEL} product result(s) for {payload['query']!r}")
        for item in payload["products"]:
            low, high = item["price_min"], item["price_max"]
            price = "price unavailable" if low is None else f"NZ${low:.2f}" if low == high else f"NZ${low:.2f}–{high:.2f}"
            status = "available online" if item["available_online"] else "unavailable online"
            print(f"- {item['title']} — {price}; {status}\n  {item['url']}")
    elif "product" in payload:
        item = payload["product"]
        price = "price unavailable" if item["price"] is None else f"NZ${item['price']:.2f}"
        print(f"{item['title']} — {price}\n{item['url']}\nAvailability: {AVAILABILITY_SCOPE}")
        print(f"Variants: {len(item['variants'])}")
    else:
        print(f"{payload['title']}\n{payload['store_page_url']}\n{payload['description']}")
        for store in payload.get("stores", []):
            details = [part for part in (store.get("address"), store.get("phone")) if part]
            summary = " — ".join(details)
            print(f"- {store['name']}" + (f": {summary}" if summary else ""))
            for line in store.get("hours", []):
                print(f"  {line}")
            if store.get("url"):
                print(f"  {store['url']}")
        print(payload["inventory_note"])
    print(f"Retrieved: {payload['retrieved_at']}\nSource: {payload['source_url']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=SKILL_NAME, description=f"Read-only public product data from {LABEL}.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    search = subparsers.add_parser("search", help="search public products")
    search.add_argument("query", help="product search terms")
    search.add_argument("--limit", type=limit_arg, default=DEFAULT_LIMIT, help=f"maximum results (1-{MAX_LIMIT})")
    search.add_argument("--timeout", type=timeout_arg, default=DEFAULT_TIMEOUT, help="network timeout seconds (1-30; default 10)")
    search.add_argument("--json", action="store_true", help="print machine-readable JSON")

    product = subparsers.add_parser("product", help="fetch a product by handle or product URL")
    product.add_argument("handle_or_url", help="product handle or storefront product URL")
    product.add_argument("--timeout", type=timeout_arg, default=DEFAULT_TIMEOUT, help="network timeout seconds (1-30; default 10)")
    product.add_argument("--json", action="store_true", help="print machine-readable JSON")

    stores = subparsers.add_parser("stores", help="fetch the retailer's verified public store page")
    stores.add_argument("--timeout", type=timeout_arg, default=DEFAULT_TIMEOUT, help="network timeout seconds (1-30; default 10)")
    stores.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "search":
            payload = search_products(args.query, args.limit, args.timeout)
        elif args.command == "product":
            payload = product_detail(args.handle_or_url, args.timeout)
        else:
            payload = store_page(args.timeout)
        emit(payload, args.json)
        return 0
    except StorefrontError as exc:
        print(f"{SKILL_NAME}: {exc}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
