#!/usr/bin/env python3
"""Read Super Butcher Australian online specials by product and variant."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

ROOT = "https://superbutcher.com.au"
COLLECTIONS = {"weekly": "this-weeks-specials", "specials": "weekly-specials-cheap-meat"}
NOTE = ("Online listings only. Offer dates, current stock and final charges unknown. "
        "Feed timestamps can be request times. Product update dates unknown.")
TERMS = "Super Butcher. Reproduction restricted by the copyright notice."


def plain(text, *, weights=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[-\u2010-\u2015\u2212]", "-", text).casefold()
    if weights:
        text = re.sub(r"(?<=\d)\s+(k?g)\b", r"\1", text)
        # Preserve numeric ranges without treating a brand like 1824 as a lower bound.
        text = re.sub(r"(\d(?:k?g)?)\s*-\s*(?=\d+(?:\.\d+)?k?g\b)", r"\1–", text)
    return " ".join(text.replace("-", " ").split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition):
    if not condition:
        raise ValueError("Unexpected product data")


def label(value):
    require(isinstance(value, str) and value.strip() and "\ufffd" not in value)
    return value.strip()


def money(value):
    require(re.fullmatch(r"[0-9]+\.[0-9]{2}", value))
    return value


def timestamp(value):
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(date.tzinfo and date <= datetime.now(timezone.utc))
    return date


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         allowed_hosts={"superbutcher.com.au"}, timeout=10, max_bytes=5000000)
    expected, actual = urlsplit(url), urlsplit(final)
    query = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != query):
        raise ValueError("Redirect changed the source path or query")
    return json.loads(body.decode("utf-8"))


def weight_text(text):
    return plain(text, weights=True)


def matches_label(row, query):
    labels = [weight_text(row[key]) for key in ("product", "option", "vendor", "product_type")]
    # Match the entire numeric weight, including any printed range. A per-kg
    # price or the tail of a decimal weight is not a pack size.
    if not re.search(r"\d+k?g\b", query) or "$" in query:
        return any(query.replace("–", " ") in text.replace("–", " ") for text in labels)
    weight = r"(?<![\d.$])(?:\d+(?:\.\d+)?(?:k?g)?–)?\d+(?:\.\d+)?k?g\b"
    for text in labels[:2]:
        for size in re.findall(weight, text):
            # Accept a space for a range dash, as in the original label search.
            pattern = re.escape(size).replace("–", "[– ]")
            hit = re.search(r"(?<![\d.$–])" + pattern + r"\b", query)
            if hit:
                name = " ".join((query[:hit.start()] + query[hit.end():]).split())
                if query.replace("–", " ") in text.replace("–", " ") or any(name in s for s in labels):
                    return True
    return False


def variant_row(product, variant):
    require(type(variant["id"]) is int and variant["id"] > 0)
    require(type(variant["product_id"]) is int and variant["product_id"] == product["id"])
    require(isinstance(variant["available"], bool))
    compare = variant["compare_at_price"]
    updated = label(variant["updated_at"])
    timestamp(updated)
    return dict(product=label(product["title"]), option=label(variant["title"]),
                vendor=product.get("vendor") if isinstance(product.get("vendor"), str) else None,
                product_type=product.get("product_type") if isinstance(product.get("product_type"), str) else None,
                price_aud=money(variant["price"]),
                compare_at_aud=None if compare is None else money(compare),
                available_online=variant["available"], updated_at=updated,
                url=f"{ROOT}/products/{product['handle']}?variant={variant['id']}")


def check_id(record, seen):
    value = record.get("id") if isinstance(record, dict) else None
    if type(value) is int and value > 0:
        require(value not in seen)
        seen.add(value)


def read_collection(url):
    rows, skipped = [], []
    listed_products = 0
    handles, product_ids, ids = set(), set(), set()
    for page in range(1, 7):
        payload = fetch_json(f"{url}/products.json?limit=100&page={page}")
        require(isinstance(payload, dict) and set(payload) == {"products"})
        products = payload["products"]
        require(isinstance(products, list) and len(products) <= 100)
        if not products:
            return rows, listed_products, page, skipped
        for number, product in enumerate(products, 1):
            # A damaged title or price cannot make repeats or truncation safe.
            check_id(product, product_ids)
            if isinstance(product, dict):
                handle = product.get("handle")
                if isinstance(handle, str) and re.fullmatch(r"[a-z0-9_-]+", handle):
                    require(handle not in handles)
                    handles.add(handle)
                variants = product.get("variants")
                if isinstance(variants, list):
                    require(len(variants) < 250)
                    for variant in variants:
                        check_id(variant, ids)
            try:
                handle, product_id, variants = product["handle"], product["id"], product["variants"]
                require(re.fullmatch(r"[a-z0-9_-]+", handle))
                require(type(product_id) is int and product_id > 0)
                label(product["title"])
                require(isinstance(variants, list) and variants)
            except (KeyError, TypeError, ValueError):
                name = (product.get("title") or product.get("handle")) if isinstance(product, dict) else None
                skipped.append(f"page {page} product {number} ({name or 'unknown'})")
                continue
            listed_products += 1
            for position, variant in enumerate(variants, 1):
                try:
                    row = variant_row(product, variant)
                except (KeyError, TypeError, ValueError, OverflowError):
                    vid = variant.get("id") if isinstance(variant, dict) else None
                    skipped.append(f"{handle} variant {position} (ID {vid or 'unknown'})")
                    continue
                rows.append(row)
    raise ValueError("Collection too large")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", choices=COLLECTIONS)
    parser.add_argument("query", nargs="?", help="product, vendor, type or option, optionally with a weight")
    parser.add_argument("--json", action="store_true")
    url = ROOT

    def meta():
        return provenance(url, "Super Butcher", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        url += "/collections/" + COLLECTIONS[args.collection]
        query = weight_text(args.query) if args.query is not None else ""
        if args.query is not None and not query:
            raise InputError("Supply a product or option label")
        rows, products, pages, skipped = read_collection(url)
        matches = [r for r in rows if matches_label(r, query)]
        info = dict(meta(), total=len(matches), listed_variants=len(rows), listed_products=products,
                    available_matches=sum(r["available_online"] for r in matches),
                    pages_checked=pages, paging_complete=True, latest_data=None, note=NOTE)
        if skipped:
            warning = f"Skipped {len(skipped)} records: " + ", ".join(skipped)
            info.update(skipped_count=len(skipped), skipped_records=skipped)
            info["note"] += " " + warning
            if not matches:
                return error_envelope(6, "Cannot verify a match. " + warning, info)
        if rows and not matches:
            raise InputError("No matching label in this collection")
        if not rows:
            info["note"] = "No products listed. Availability unknown. " + NOTE
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except (nzfetch.UnexpectedReply, json.JSONDecodeError):
        return error_envelope(6, "Invalid JSON from Super Butcher", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return error_envelope(6, "Changed or incomplete Super Butcher collection", meta())


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**data["meta"]))
        print("{total} of {listed_variants} variants across {listed_products} products | "
              "flagged available online {available_matches} | paging complete | {note}".format(**data["meta"]))
        for row in data["results"]:
            print("{product} | {option} | AUD {price_aud} | online flag {available_online} | "
                  "feed timestamp {updated_at} | {url}".format(**row))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
