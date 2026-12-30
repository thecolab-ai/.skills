#!/usr/bin/env python3
"""Read Kings Seeds NZ seed collections and packet prices."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SITE = "https://www.kingsseeds.co.nz"
HOSTS = ("www.kingsseeds.co.nz",)
OWNER = "Kings Seeds (NZ) Ltd"
TERMS = "https://www.kingsseeds.co.nz/pages/terms-conditions"
NOTE = ("Only .pkt seed packets. Retail NZD per listed packet, GST included unless otherwise "
        "stated. Freight excluded. Feed updates may reflect retrieval, price change date unknown. "
        "Availability is an online flag, physical stock unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("blank or missing text field")
    return " ".join(value.split())


def handle(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9-]+", value):
        raise ValueError("unexpected Kings Seeds handle")
    return value


def updated(row):
    stamp = datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("invalid or future update timestamp")
    return stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch_text(url, *, api=False):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=15, max_bytes=4_000_000,
                                         accept="application/json,*/*" if api else "*/*", expect_json=api)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True, errors="strict")
            != parse_qs(expected.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested resource or query")
    return body.decode("utf-8")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch_json(url):
    return json.loads(fetch_text(url, api=True), object_pairs_hook=unique_fields)


def page(url, key, size, index):
    data = fetch_json(f"{url}?limit={size}&page={index}")
    if not isinstance(data, dict) or set(data) != {key}:
        raise ValueError(f"unrecognised {key} feed")
    rows = data[key]
    if not isinstance(rows, list) or len(rows) > size:
        raise ValueError(f"unexpected {key} page")
    return rows


def row_name(row, fallback):
    if isinstance(row, dict):
        for field in ("title", "handle"):
            if isinstance(row.get(field), str) and row[field].strip():
                return text(row[field])
    return fallback


def collections(skipped, *, seed_titles_only):
    items = {}
    seen = set()
    for index in range(1, 6):
        rows = page(SITE + "/collections.json", "collections", 250, index)
        for pos, row in enumerate(rows, 1):
            key = row.get("handle") if isinstance(row, dict) else None
            if isinstance(key, str) and key:
                if key in seen:
                    raise ValueError("repeated collection across pages")
                seen.add(key)
            try:
                key = handle(key)
                item = {"title": text(row["title"]), "handle": key, "updated_at": updated(row),
                        "url": SITE + "/collections/" + key}
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                skipped.append("Collection " + row_name(row, f"page {index} row {pos}"))
                continue
            items[key] = item
        if len(rows) < 250:
            seeds = {k: v for k, v in items.items() if re.search(r"\bseeds?\b", v["title"], re.I)}
            if (items or skipped) and not seeds:
                raise ValueError("no recognisable seed collections in populated index")
            return seeds if seed_titles_only else items
    raise ValueError("incomplete collection index after five pages")


def variant(product, item):
    key, variant_id = handle(product["handle"]), item["id"]
    if (type(variant_id) is not int or variant_id <= 0 or type(product["id"]) is not int
            or product["id"] != item["product_id"] or type(item["available"]) is not bool):
        raise ValueError("invalid product, variant or availability")
    sku = text(item["sku"])
    price = item["price"]
    if not isinstance(price, str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)\.[0-9]{2}", price):
        raise ValueError("unexpected NZD price")
    label = text(item["title"])
    tags = product.get("tags")
    badges = []
    if isinstance(tags, list):
        badges = [v.removeprefix("badge::") for v in tags
                  if isinstance(v, str) and v.startswith("badge::") and v[7:].strip()]
    return {"badges": badges, "title": text(product["title"]), "variant": label if label != "Default Title" else None,
            "sku": sku, "price_nzd": None if price == "0.00" else price,
            "available_online": item["available"], "updated_at": None,
            "url": f"{SITE}/products/{key}?variant={variant_id}"}


def check_identities(product, seen, handles, variants, skus):
    # A bad price, missing handle or other malformed field cannot make
    # another row with the same identity unambiguous.
    if not isinstance(product, dict):
        return
    pid, key = product.get("id"), product.get("handle")
    if type(pid) is int and pid > 0:
        if pid in seen:
            raise ValueError("duplicate product across feed")
        seen.add(pid)
    if isinstance(key, str) and key:
        if key in handles:
            raise ValueError("duplicate product link across feed")
        handles.add(key)
    options = product.get("variants")
    if isinstance(options, list):
        for option in options:
            if not isinstance(option, dict):
                continue
            vid, sku = option.get("id"), option.get("sku")
            if type(vid) is int and vid > 0:
                variants[vid] += 1
            if isinstance(sku, str) and sku.strip().endswith(".pkt"):
                skus[text(sku)] += 1


def products(url, skipped):
    # The collection index count can include products absent from the storefront.
    html = fetch_text(url)
    html = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", html, flags=re.I | re.S)
    if re.search(r"under maintenance|temporarily (?:offline|unavailable)|service unavailable|unable to load", html, re.I):
        raise ValueError("storefront unavailable")
    counts = re.findall(r'<span class="boost-pfs-filter-total-product">\s*([0-9]+) Products?\s*</span>', html, re.I)
    if len(counts) != 1 or not 0 <= int(counts[0]) <= 250:
        raise ValueError("missing or unsupported storefront count (expected 0 to 250)")
    total = int(counts[0])
    if not total:
        if ("</html>" not in html or re.search(
                r"""maintenance|unable to load|unavailable|/products/|rel\s*=\s*['"]?next|[?&]page=""", html, re.I)):
            raise ValueError("Inconsistent empty collection")
        if page(url + "/products.json", "products", 50, 1):
            raise ValueError("Products despite zero storefront count")
        return [], 0, 0
    seen, handles, candidates = set(), set(), []
    variants, skus = Counter(), Counter()
    omitted = 0
    for index in range(1, (total + 49) // 50 + 1):
        batch = page(url + "/products.json", "products", 50, index)
        if len(batch) != min(50, total - (index - 1) * 50):
            raise ValueError(f"incomplete or changed collection, expected {total} products across all pages")
        for pos, product in enumerate(batch, 1):
            check_identities(product, seen, handles, variants, skus)
            try:
                pid = product["id"]
                key = handle(product["handle"])
                if type(pid) is not int or pid <= 0:
                    raise ValueError("invalid product ID")
            except (ValueError, KeyError, TypeError):
                skipped.append("Product " + row_name(product, f"page {index} row {pos}"))
                omitted += 1
                continue
            try:
                options = product["variants"]
                if not isinstance(options, list) or not 0 < len(options) < 100:
                    raise ValueError("missing or truncated variant list")
                # Other feed variants include bulk lots not offered on the retail page.
                packets = [v for v in options if text(v["sku"]).endswith(".pkt")]
                if not packets:
                    continue
                packet, = packets
                result = variant(product, packet)
            except (ValueError, KeyError, TypeError):
                skipped.append("Product " + row_name(product, key))
                omitted += 1
                continue
            candidates.append((packet["id"], result))
    results = []
    for vid, row in candidates:
        if variants[vid] > 1 or skus[row["sku"]] > 1:
            skipped.append(f"Duplicate packet {row['title']} ({row['sku']})")
            omitted += 1
        else:
            results.append(row)
    if not results:
        if omitted:
            raise ValueError("no verifiable packets, skipped " + ", ".join(skipped))
        raise InvalidInput("no .pkt listings found in this collection")
    return results, total, total - len(results) - omitted


def lookup(args, url):
    words = plain(args.query).split() if args.query is not None else []
    if args.query is not None and not words:
        raise InvalidInput("provide search words")
    skipped = []
    seed_titles_only = args.command == "collections" and not words
    index = collections(skipped, seed_titles_only=seed_titles_only)
    scope = "Collections with Seed or Seeds as a word in the title." if seed_titles_only else "Public collections."
    info = dict(scope=scope + " No guarantee of packet availability.")
    if args.command == "collections":
        rows = list(index.values())
        keys = ("title", "handle")
    else:
        if args.collection not in index:
            if skipped:
                raise ValueError("cannot verify handle, skipped " + ", ".join(skipped))
            raise InvalidInput("unknown collection handle, use collections to list handles")
        rows, total, without = products(url, skipped)
        keys = ("title", "variant", "sku")
        info.update(collection=args.collection, collection_products=total, note=NOTE,
                    collection_updated_at=index[args.collection]["updated_at"],
                    products_without_pkt=without, currency="NZD")
    matches = []
    for row in rows:
        haystack = plain(" ".join([row[k] or "" for k in keys] + row.get("badges", [])))
        if all(word in haystack for word in words):
            matches.append(row)
    if rows and not matches and skipped:
        raise ValueError("cannot verify match in partial catalogue, skipped " + ", ".join(skipped))
    if rows and not matches:
        raise InvalidInput("no matching records in the selected catalogue scope")
    meta = provenance(url, OWNER)
    meta["latest_data"] = max((r["updated_at"] for r in matches), default=None) if args.command == "collections" else None
    if not rows:
        info["note" if args.command == "products" else "scope"] += " None listed. Availability unknown."
    meta.update(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    meta.update(info, terms_url=TERMS, total=len(matches), before_filter=len(rows), paging_complete=True)
    if args.command == "products":
        meta["unknown_prices"] = sum(row["price_nzd"] is None for row in matches)
        if meta["unknown_prices"]:
            meta["note"] += " Zero feed prices are shown as unknown. They do not mean free."
    return result_envelope(matches, meta)


def display(data):
    meta = data["meta"]
    print(f"{meta['total']} of {meta['before_filter']} records matching, all pages read")
    if meta["partial"]:
        print("Skipped", meta["skipped_count"], *meta["skipped"])
    for row in data["results"]:
        if "handle" in row:
            print(f"{row['handle']} | {row['title']} | updated {row['updated_at']}")
        else:
            amount = "NZD " + row["price_nzd"] if row["price_nzd"] else "price unknown"
            print(f"{row['title']} | {row['variant'] or 'quantity unknown'} | SKU {row['sku'] or 'unknown'}")
            print(f"  {amount} | online flag {row['available_online']} | price change date unknown\n  {row['url']}")
            if row["badges"]:
                print("  Badges", ", ".join(row["badges"]))
    if "note" in meta:
        print("Collection updated", meta["collection_updated_at"])
        print(f'{meta["collection_products"]} products, {meta["products_without_pkt"]} without .pkt')
        print(meta["note"])
    else:
        print(meta["scope"])
    print(f"{meta['source_url']} | retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("collections", "products"):
        cmd = sub.add_parser(name, allow_abbrev=False, help="list collection handles" if name == "collections" else "list .pkt packets in one seed collection")
        if name == "products":
            cmd.add_argument("collection", help="exact handle from collections")
        cmd.add_argument("--query", help="require every word in the record")
        cmd.add_argument("--json", action="store_true", help="print JSON")
    url = SITE + "/collections.json"
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.command == "products":
            if not re.fullmatch(r"[a-z0-9-]+", args.collection):
                args.collection = plain(args.collection).replace(" ", "-")
            if not re.fullmatch(r"[a-z0-9-]+", args.collection):
                raise InvalidInput("use a collection handle from collections")
            url = SITE + "/collections/" + args.collection
        data = lookup(args, url)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.UnexpectedReply:
        code, message = 6, "invalid Kings Seeds JSON"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"Kings Seeds catalogue error: {exc}"
    else:
        if args.json:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
