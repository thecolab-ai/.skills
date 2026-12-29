#!/usr/bin/env python3
"""Read Pace Athletic size options and branch pickup labels."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.paceathletic.com"
BASE = "https://" + HOST
LIMIT = 5
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
TERMS = "Ordinary personal, non-commercial browsing only. Pace Athletic terms apply."


def normalise(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and sorted(parse_qsl(actual.query, keep_blank_values=True)) ==
            sorted(parse_qsl(expected.query, keep_blank_values=True)))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def read(url, *, pickup=False):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=12 if pickup else 10,
        max_bytes=5_000_000 if pickup else 2_000_000, expect_json=not pickup,
        accept="text/html,*/*" if pickup else "application/json,*/*")
    if not same_request(url, final):
        raise ValueError("Unexpected storefront redirect")
    return body.decode("utf-8")


def fetch(url):
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate storefront field")
        return fields

    return json.loads(read(url), object_pairs_hook=unique_fields)


def required(value, kind=str):
    if type(value) is not kind or (kind in (str, list) and not value) or (
        kind is str and not value.strip()
    ):
        raise ValueError(f"expected a non-empty {kind.__name__} field")
    return value


def verified(items, identity, convert, kind, skipped):
    rows = []
    counts = Counter()
    for index, item in enumerate(items, 1):
        key = None
        try:
            # A malformed row can still contradict another row with the same ID.
            key = identity(item)
            counts[key] += 1
            rows.append((key, convert(item, key)))
        except (KeyError, ValueError, TypeError):
            if isinstance(item, dict):
                name = item.get("title") or item.get("handle") or item.get("id")
            else:
                name = key
            if skipped is not None:
                skipped.append(f"{kind} {index} ({name or 'unnamed'})")
    if skipped is not None:
        skipped.extend(f"{kind} duplicate ({key})" for key, _ in rows if counts[key] > 1)
    rows = [row for key, row in rows if counts[key] == 1]
    if not rows:
        raise ValueError(f"No verified {kind} rows")
    return rows


def suggestions(data, skipped=None):
    items = data["resources"]["results"]["products"]
    if "error" in data or "errors" in data:
        raise ValueError("Suggestion request failed")
    if items == []:
        if data != {"resources": {"results": {"products": []}}}:
            raise ValueError("Unrecognised empty suggestion reply")
        return []
    if len(required(items, list)) > LIMIT:
        raise ValueError("unexpected suggestion count")

    def suggestion(item, handle):
        if not HANDLE.fullmatch(handle):
            raise ValueError("unexpected product handle")
        return dict(title=required(item["title"]), handle=handle, url=BASE + "/products/" + handle)

    return verified(items, lambda item: required(item["handle"]), suggestion, "suggestion", skipped)


def optional_sku(value):
    if value is None:
        return None
    if type(value) is not str:
        raise ValueError("expected a string or null sku")
    return value.strip() or None


def variants(handle, product, skipped=None):
    if product["handle"] != handle:
        raise ValueError("different product returned")
    product_id = required(product["id"], int)
    title = required(product["title"])
    items = required(product["variants"], list)
    if len(items) >= 250:
        raise ValueError("possibly capped variant list")

    def variant(item, key):
        if item["product_id"] != product_id or key <= 0:
            raise ValueError("variant identity mismatch")
        return dict(title=title, variant=required(item["title"]), variant_id=str(key),
                    sku=optional_sku(item.get("sku")), updated_at=None,
                    url=f"{BASE}/products/{handle}?variant={key}")

    return verified(items, lambda item: required(item["id"], int), variant, "variant", skipped)


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("missing or ambiguous pickup markup")
    return matches[0]


def plain(text):
    return required(" ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split()))


def branches(page, variant, skipped=None):
    root = variant["url"].split("?")[0]
    if "</html>" not in page or one(r'<link rel="canonical" href="([^"]+)"', page) != root:
        raise ValueError("incomplete or different product page")
    block = one(r'<pickup-availability\b.*?</pickup-availability>', page)
    key = one(r'\bid="pickup-availability-([0-9]+)"', block)
    header, *stores = block.split('<div class="pickup-location">')
    subdued = re.findall(r'<p class="text-subdued text-sm">(.*?)</p>', header, re.S)
    if (key != variant["variant_id"]
            or plain(one(r'<p class="h5">(.*?)</p>', header)) != variant["title"]):
        raise ValueError("product or selected size disagrees with feed")
    if variant["variant"] == "Default Title":
        if len(subdued) > 1 or (subdued and plain(subdued[0]) != variant["variant"]):
            raise ValueError("product or selected size disagrees with feed")
    elif len(subdued) != 1 or plain(subdued[0]) != variant["variant"]:
        raise ValueError("product or selected size disagrees with feed")
    if (not stores or "</x-drawer>" not in stores[-1]
            or len(stores) < block.count('class="pickup-location__')):
        raise ValueError("branch list incomplete or unavailable for this size")
    labels = {"available": "IN STOCK FOR CLICK & COLLECT",
              "unavailable": "NOT AVAILABLE FOR PICKUP AT THIS STORE"}

    def branch_name(store):
        return plain(one(r'<p class="bold">(.*?)</p>', store))

    def branch(store, name):
        flag, label = one(r'<span class="pickup-location__(\w+)">(.*?)</span>', store)
        if plain(label) != labels.get(flag):
            raise ValueError("unknown pickup label")
        address = plain(one(r'<p>(.*?)</p>', store))
        if not address.endswith("Australia"):
            raise ValueError("unknown branch address format")
        ready = re.findall(r"<div>\s*(Usually ready [^<]+)</div>", store)
        return dict(branch=name, address=address, pickup=labels[flag],
                    pickup_estimate=plain(ready[0]) if flag == "available" and len(ready) == 1 else None)

    return verified(stores, branch_name, branch, "branch", skipped)


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("search", "sizes", "pickup"):
        command = commands.add_parser(name)
        command.add_argument("query" if name == "search" else "handle")
        if name == "pickup":
            command.add_argument("variant_id", help="exact ID from sizes")
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    skipped = []

    def meta():
        return dict(provenance(url, "Pace Athletic", licence=TERMS),
                    skipped=skipped.copy(), skipped_count=len(skipped))

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            query = normalise(args.query)
            if not 1 <= len(query) <= 100:
                raise InputError("enter a keyword of 1–100 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
            rows = suggestions(fetch(url), skipped)
            info = dict(meta(), total=None, paging_complete=False,
                        scope="Suggestions only. No source date or catalogue total supplied.")
            if not rows:
                info["scope"] += " No suggestions listed. Catalogue coverage unknown."
        else:
            if not HANDLE.fullmatch(args.handle):
                raise InputError("use a product handle from search")
            if args.command == "pickup" and not re.fullmatch("[0-9]{1,20}", args.variant_id):
                raise InputError("use a numeric variant ID from sizes")
            url = BASE + "/products/" + args.handle + ".json"
            feed = fetch(url)
            product = required(feed["product"], dict)
            for block in (feed, product):
                if any(block.get(key) for key in ("error", "errors", "next", "next_page", "has_next_page")):
                    raise ValueError("failed or paged product feed")
            rows = variants(args.handle, product, skipped)
            info = dict(meta(), latest_data=None,
                        total=len(rows) + len(skipped), paging_complete=not skipped,
                        scope="Listed options for one product. Stock and update times unknown.")
            if args.command == "pickup":
                selected = next((r for r in rows if r["variant_id"] == args.variant_id), None)
                if selected is None:
                    if skipped:
                        raise ValueError("Incomplete sizes. Variant match unknown.")
                    raise InputError("Unknown variant for this product. Check sizes.")
                url = selected["url"]
                page = read(url, pickup=True)
                rows = branches(page, selected, skipped)
                info = dict(meta(), variant=selected, product_source=info, total=None,
                            paging_complete=False, scope="Displayed branches only. Pickup labels "
                            "are undated. Freshness and other locations unknown. No reservation.")
        if skipped:
            info["scope"] += " Partial results. Skipped entries unknown."
        info["returned"] = len(rows)
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if isinstance(exc, nzfetch.UnexpectedReply) and "HTTP 404" in str(exc):
            return error_envelope(6, f"Source not found (HTTP 404). Check the handle. {exc}", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Unexpected storefront data ({exc})", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print(f"{info['returned']} returned. {info['scope']}")
        product = info.get("product_source", info)
        if "variant" in info:
            variant = info["variant"]
            print(variant["title"], variant["variant"], variant["sku"] or "unknown")
        for row in result["results"]:
            if "branch" in row:
                print(row["branch"], row["pickup"], row["address"], sep=" • ")
                if row["pickup_estimate"]:
                    print(" ", row["pickup_estimate"])
            elif "variant_id" in row:
                print(row["title"], row["variant"], row["sku"] or "unknown", row["variant_id"])
            else:
                print(row["title"], row["handle"], row["url"])
        if product.get("latest_data"):
            print("Product updated", product["latest_data"])
        print(TERMS)
        for source in [info] + ([product] if info is not product else []):
            print(f"{source['source_url']} retrieved {source['retrieved_at']}")
    if "--json" not in argv and result["meta"].get("skipped"):
        print("Skipped", result["meta"]["skipped_count"], *result["meta"]["skipped"], sep=" | ", file=sys.stderr)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
