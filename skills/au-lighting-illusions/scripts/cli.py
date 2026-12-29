#!/usr/bin/env python3
"""Read Australian Lighting Illusions fan and light prices, dimensions, fittings and performance specs by product URL. Excludes stock and installation advice."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import streamed_panel, unstruck_prices, visible_html

ROOT = "https://www.lightingillusions.com.au/product/"
NOTE = ("Undated listing. One option only. Stock and missing specifications unknown. "
        "Price excludes delivery. Units as published.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, parts.query


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible_text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def unique_fields(pairs):
    fields = dict(pairs)
    require(len(fields) == len(pairs), "Duplicate product field")
    return fields


def component_start(data, position):
    """Find the enclosing object, ignoring braces in earlier JSON strings."""
    depth = 0
    quoted = False
    for i in range(position - 1, -1, -1):
        if data[i] == '"':
            j = i - 1
            while j >= 0 and data[j] == "\\":
                j -= 1
            if (i - j - 1) % 2 == 0:
                quoted = not quoted
        elif not quoted and data[i] == "}":
            depth += 1
        elif not quoted and data[i] == "{":
            if not depth:
                return i
            depth -= 1
    raise ValueError("Missing product component")


def specifications(page, ident, sku):
    # The source sends the three public spec tables in the product component.
    chunks = [json.loads(chunk)[1] for chunk in re.findall(
        r'self.__next_f.push\((\[1,.*?\])\)</script>', page, re.S)]
    # A transport chunk can end mid-table. Decode the object for this option
    # so neighbouring products cannot supply its fields.
    data = "".join(chunk for chunk in chunks if isinstance(chunk, str))
    marker = f'"product":{{"id":{ident},"sku":"{sku}"'
    require(data.count(marker) == 1, "Missing or ambiguous specification product")
    start = component_start(data, data.index(marker))
    decoder = json.JSONDecoder(object_pairs_hook=unique_fields)
    component, end = decoder.raw_decode(data, start)
    product = component["product"]
    require(isinstance(product, dict) and str(product.get("id")) == str(ident)
            and product.get("sku") == sku, "Specification product changed")
    sections = (("specsData", "specifications"), ("dimensionData", "dimensions"),
                ("performanceSpecsData", "performance"))
    tables = product if any(key in product for key, _ in sections) else component
    rows, counts, skipped = [], {}, []
    for key, section in sections:
        entries = tables.get(key)
        require(data[start:end].count(f'"{key}":') == 1 and isinstance(entries, list),
                "Missing or ambiguous " + section)
        counts[section] = 0
        for position, entry in enumerate(entries, 1):
            name = entry.get("name") if isinstance(entry, dict) else None
            value = entry.get("value") if isinstance(entry, dict) else None
            if not all(isinstance(x, str) and x.strip() and not x.startswith("$") and "\ufffd" not in x
                       for x in (name, value)):
                label = name if isinstance(name, str) and name.strip() else "unnamed field"
                skipped.append(f"{section} row {position} / {label}")
                continue
            rows.append(dict(section=section, name=name, value=value))
            counts[section] += 1
    require(tables["specsData"] and rows, "Empty or unreadable specification tables")
    return rows, counts, skipped


def parse(page, url):
    page = visible_html(page, keep_scripts=True, prices=True, retain_hidden=streamed_panel(page))
    require(page.rstrip().endswith("</html>"), "Incomplete page")
    if "<title>Not Found</title>" in page and 'id="structuredProductData"' not in page:
        raise InputError("Product not found. Check the exact slug and ID.")
    item = json.loads(one(r'id="structuredProductData">(.*?)</script>', page), object_pairs_hook=unique_fields)
    offer = item["offers"]
    sku, model, name = item["sku"], item["mpn"], item["name"]
    price, currency = offer["price"], offer["priceCurrency"]
    require(item["@type"] == "Product" and offer["@type"] == "Offer" and isinstance(offer["url"], str)
            and endpoint(offer["url"]) == endpoint(url)
            and str(item["productID"]) == url.rsplit("-", 1)[1], "Different product returned")
    require(isinstance(model, str) and model.strip() and re.fullmatch(r"[0-9]+", sku)
            and isinstance(name, str) and plain(name)
            and plain(visible_text(one(r"<h1[^>]*>(.*?)</h1>", page)).replace(" | ", " - ")) == plain(name)
            and visible_text(one(r'class="single-product-summary__meta_tab_sku">(.*?)</span>', page))
            == "SKU - " + sku, "Product identity mismatch")
    visible = unstruck_prices(one(r'class="single-product-summary__total-price">(.*?)</span>', page),
                              amount_context=True)
    require(currency == "AUD" and re.fullmatch(r"\d+\.\d\d", price)
            and visible_text(visible).replace(" ", "").replace(",", "") == "$" + price,
            "Missing or inconsistent price")
    brand = item.get("brand")
    if isinstance(brand, dict):
        brand = brand.get("name")
    gtin = item.get("gtin13")
    rows, counts, skipped = specifications(page, item["productID"], sku)
    return rows, dict(latest_data=None, name=name, sku=sku, model=model, price=price,
                      brand=brand if isinstance(brand, str) and brand.strip() else None,
                      gtin13=str(gtin) if re.fullmatch(r"[0-9]{13}", str(gtin)) else None,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                      currency=currency, counts=counts, total=len(rows), paginated=False, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Lighting Illusions product URL or slug ending in its ID")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Lighting Illusions", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        slug = args.product.strip().removeprefix(ROOT).removesuffix("/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,255}-[0-9]+", slug):
            raise InputError("Expected an exact product slug ending in -ID")
        url += slug
        page = fetch_text(url, allowed_hosts={"www.lightingillusions.com.au"}, timeout=14, max_bytes=2_000_000)
        rows, info = parse(page, url)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Lighting Illusions product not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Lighting Illusions product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(f"{meta['name']} • {meta['model']} • SKU {meta['sku']} • AUD {meta['price']}")
        if meta["brand"]:
            print("Brand", meta["brand"])
        if meta["gtin13"]:
            print("GTIN-13", meta["gtin13"])
        print(f"{meta['total']} listed fields")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in rows:
            print(row["section"], row["name"], row["value"], sep=" | ")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
