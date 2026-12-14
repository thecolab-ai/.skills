#!/usr/bin/env python3
"""Read-only Pet Central NZ Shopify catalogue CLI."""
from __future__ import annotations
import argparse, datetime as dt, http.client, json, math, re, sys, urllib.error, urllib.parse, urllib.request
from typing import Any

BASE = "https://petcentral.co.nz"
UA = "TheColabSkills/1.0 (+https://github.com/thecolab-ai/.skills; read-only)"
MAX_LIMIT = 50
MAX_RESPONSE_BYTES = 5_000_000

class CliError(Exception): pass

def allowed(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.hostname in {"petcentral.co.nz", "www.petcentral.co.nz"} and parsed.username is None and parsed.password is None and port in (None, 443)

class StorefrontRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl): raise CliError("refusing redirect outside the Pet Central HTTPS storefront")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def timestamp() -> str: return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
def limit(value: str) -> int:
    try: n = int(value)
    except ValueError as e: raise argparse.ArgumentTypeError("must be an integer") from e
    if not 1 <= n <= MAX_LIMIT: raise argparse.ArgumentTypeError(f"must be 1-{MAX_LIMIT}")
    return n

def get(url: str, timeout: int) -> tuple[bytes, str]:
    if not allowed(url): raise CliError("refusing request outside the Pet Central HTTPS storefront")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, text/html;q=0.8"})
    try:
        with urllib.request.build_opener(StorefrontRedirectHandler()).open(req, timeout=timeout) as r:
            if not allowed(r.url): raise CliError("refusing response outside the Pet Central HTTPS storefront")
            body = r.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES: raise CliError("upstream response exceeded the 5 MB safety limit")
            return body, r.url
    except urllib.error.HTTPError as e: raise CliError(f"upstream returned HTTP {e.code} for {url}") from e
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e: raise CliError(f"network error for {url}: {getattr(e, 'reason', str(e))}") from e

def price_nzd(value: Any) -> float | None:
    if isinstance(value, bool): return None
    try: amount = value / 100 if isinstance(value, int) else float(value)
    except (OverflowError, TypeError, ValueError): return None
    return round(amount, 2) if math.isfinite(amount) and amount >= 0 else None

def parse_json_object(body: bytes, label: str) -> dict[str, Any]:
    try: data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e: raise CliError(f"invalid JSON from {label}") from e
    if not isinstance(data, dict): raise CliError(f"unexpected JSON shape from {label}")
    return data

def normalize_tags(value: Any) -> list[str]:
    if isinstance(value, list): return [str(t).strip() for t in value if str(t).strip()]
    if isinstance(value, str): return [part.strip() for part in value.split(",") if part.strip()]
    return []

def normalize_images(raw_images: Any) -> list[str]:
    if not isinstance(raw_images, list): return []
    urls: list[str] = []
    for item in raw_images:
        src = item.get("src") if isinstance(item, dict) else item if isinstance(item, str) else None
        if isinstance(src, str) and src.strip():
            src = src.strip()
            urls.append("https:" + src if src.startswith("//") else src)
    return urls

def product(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict): raise CliError("unexpected Pet Central product response shape")
    raw_variants = raw.get("variants")
    variants: list[Any] = raw_variants if isinstance(raw_variants, list) else []
    if raw.get("id") is None or not str(raw.get("title") or "").strip() or not str(raw.get("handle") or "").strip() or not variants or not all(isinstance(v, dict) and v.get("id") is not None and price_nzd(v.get("price")) is not None for v in variants):
        raise CliError("unexpected Pet Central product response shape")
    prices = [price for v in variants if isinstance(v, dict) and (price := price_nzd(v.get("price"))) is not None]
    available = raw.get("available")
    if available is None:
        variant_avail = [v.get("available") if isinstance(v.get("available"), bool) else None for v in variants if isinstance(v, dict)]
        if any(a is True for a in variant_avail):
            available = True
        elif variant_avail and all(a is False for a in variant_avail):
            available = False
        else:
            available = None
    product_type = raw.get("product_type")
    if not product_type: product_type = raw.get("type") or ""
    return {"id": raw.get("id"), "title": raw.get("title") or "", "handle": raw.get("handle") or "", "url": BASE + "/products/" + str(raw.get("handle") or ""), "vendor": raw.get("vendor") or "", "product_type": product_type, "tags": normalize_tags(raw.get("tags")), "available": available, "price_min_nzd": min(prices) if prices else None, "price_max_nzd": max(prices) if prices else None, "variants": [{"id": v.get("id"), "title": v.get("title"), "sku": v.get("sku"), "available": v.get("available"), "price_nzd": price_nzd(v.get("price"))} for v in variants if isinstance(v, dict)], "images": normalize_images(raw.get("images"))}

def fetch_products(page: int, timeout: int) -> tuple[list[dict[str, Any]], str]:
    body, final = get(f"{BASE}/products.json?limit=250&page={page}", timeout)
    data = parse_json_object(body, "Shopify products endpoint")
    raw_products = data.get("products")
    if not isinstance(raw_products, list): raise CliError("unexpected JSON shape from Shopify products endpoint")
    return [p for p in raw_products if isinstance(p, dict)], final

def search(query: str, page: int, max_results: int, timeout: int) -> dict[str, Any]:
    if not query.strip(): raise CliError("search query must not be empty")
    rows, url = fetch_products(page, timeout)
    needle = query.casefold()
    matches = [product(p) for p in rows if needle in (str(p.get("title", "")) + " " + str(p.get("vendor", "")) + " " + str(p.get("product_type") or p.get("type") or "") + " " + " ".join(normalize_tags(p.get("tags")))).casefold()]
    return {"source": "shopify-products-json", "source_url": url, "retrieved_at": timestamp(), "query": query, "page": page, "limit": max_results, "results": matches[:max_results], "catalogue_page_count": len(rows), "note": "Public catalogue snapshot only; product suitability is not veterinary advice."}

def detail(value: str, timeout: int) -> dict[str, Any]:
    if "://" in value:
        parsed = urllib.parse.urlparse(value)
        if not allowed(value) or "/products/" not in parsed.path: raise CliError("provide a Pet Central HTTPS /products/<handle> URL")
        value = parsed.path.split("/products/", 1)[1]
    handle = urllib.parse.unquote(value.rstrip("/").split("/products/")[-1].split("?")[0]).removesuffix(".js")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", handle): raise CliError("provide a Pet Central product handle or HTTPS /products/<handle> URL")
    url = f"{BASE}/products/{urllib.parse.quote(handle)}.js"
    body, final = get(url, timeout)
    raw = parse_json_object(body, "Shopify product endpoint")
    return {"source": "shopify-product-json", "source_url": final, "retrieved_at": timestamp(), "product": product(raw), "note": "Public product data only; verify nutrition and health decisions with an appropriate professional."}

def collections(timeout: int) -> dict[str, Any]:
    body, final = get(BASE + "/collections.json?limit=250", timeout)
    data = parse_json_object(body, "Shopify collections endpoint")
    raw_collections = data.get("collections")
    if not isinstance(raw_collections, list): raise CliError("unexpected JSON shape from Shopify collections endpoint")
    rows = [{"id": c.get("id"), "title": c.get("title"), "handle": c.get("handle"), "url": BASE + "/collections/" + str(c.get("handle") or "")} for c in raw_collections if isinstance(c, dict)]
    return {"source": "shopify-collections-json", "source_url": final, "retrieved_at": timestamp(), "results": rows}

def emit(data: dict[str, Any], as_json: bool) -> None:
    if as_json: print(json.dumps(data, ensure_ascii=False, indent=2)); return
    if data.get("source") == "shopify-collections-json":
        for c in data.get("results", []): print(f"{c.get('title')} | {c.get('url', '')}")
        return
    for p in data.get("results", [data.get("product")] if data.get("product") else []): print(f"{p.get('title')} | ${p.get('price_min_nzd', '-') } | {p.get('url', '')}")

def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only Pet Central NZ public Shopify catalogue CLI.")
    ap.add_argument("--timeout", type=limit, default=10, help="network timeout seconds, 1-50 (default: 10)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="search one bounded Shopify catalogue page"); s.add_argument("query"); s.add_argument("--page", type=limit, default=1); s.add_argument("--limit", type=limit, default=12); s.add_argument("--json", action="store_true")
    p = sub.add_parser("product", help="get product detail by handle or URL"); p.add_argument("handle_or_url"); p.add_argument("--json", action="store_true")
    c = sub.add_parser("collections", help="list public collections"); c.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        data = search(a.query, a.page, a.limit, a.timeout) if a.cmd == "search" else detail(a.handle_or_url, a.timeout) if a.cmd == "product" else collections(a.timeout)
        emit(data, a.json)
    except CliError as e: print(f"petcentral-nz: {e}", file=sys.stderr); return 1
    return 0
if __name__ == "__main__": raise SystemExit(main())
