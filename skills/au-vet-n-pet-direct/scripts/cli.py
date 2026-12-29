#!/usr/bin/env python3
"""Check vet-n-pet DIRECT pack prices and recurring delivery offers."""
import argparse
from collections import Counter
import unicodedata
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.vetnpetdirect.com.au"
BASE = "https://" + HOST
LIMIT = 5
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
TERMS = "Shopping use only under vet-n-pet DIRECT terms."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                          allowed_hosts=[HOST], timeout=10, max_bytes=2_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or parameters")
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def required(value, kind=str):
    if type(value) is not kind or (kind in (str, list) and not value) or (
        kind is str and not value.strip()
    ):
        raise ValueError(f"expected a non-empty {kind.__name__} field")
    return value


def money(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]{2}", required(value)):
        raise ValueError("unexpected dollar amount")
    return value


def omission(item, position, reason):
    fields = item if isinstance(item, dict) else {}
    label = fields.get("title") or fields.get("sku") or fields.get("handle") or f"Row {position}"
    return dict(row=position, label=str(label)[:160], reason=str(reason))


def suggestions(data, skipped=None):
    if skipped is None:
        skipped = []
    items = data["resources"]["results"]["products"]
    if data != {"resources": {"results": {"products": items}}}:
        raise ValueError("Unrecognised suggestion response")
    if items == []:
        return []
    if len(required(items, list)) > LIMIT:
        raise ValueError("unexpected suggestion count")
    handles = Counter(i["handle"] for i in items if isinstance(i, dict) and isinstance(i.get("handle"), str))
    rows = []
    for pos, item in enumerate(items, 1):
        try:
            handle = required(item["handle"])
            if not HANDLE.fullmatch(handle) or handles[handle] != 1:
                raise ValueError("unexpected or duplicate product handle")
            available = required(item["available"], bool) if "available" in item else None
            rows.append(dict(title=required(item["title"]), handle=handle,
                             storefront_available=available, url=BASE + "/products/" + handle))
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(omission(item, pos, exc))
    return rows


def plans(ajax):
    result = {}
    groups = ajax["selling_plan_groups"]
    if not isinstance(groups, list):
        raise ValueError("missing plan groups")
    for group in groups:
        label = required(group["name"])
        if "autoship" not in label.lower().replace("-", ""):
            raise ValueError("unknown plan type")
        for plan in required(group["selling_plans"], list):
            key = required(plan["id"], int)
            interval = required(plan["name"])
            if key in result or plan["recurring_deliveries"] is not True:
                raise ValueError("duplicate or non-recurring plan")
            result[key] = (required(group["id"]), label, interval)
    return result


def recurring(variant, index):
    allocations = variant["selling_plan_allocations"]
    if not isinstance(allocations, list) or variant["requires_selling_plan"] is not False:
        raise ValueError("missing plans or one-time price unavailable")
    prices, seen = {}, set()
    for entry in allocations:
        key = required(entry["selling_plan_id"], int)
        group_id, label, interval = index[key]
        amount = required(entry["per_delivery_price"], int)
        if (key in seen or entry["selling_plan_group_id"] != group_id or amount <= 0
                or entry["price"] != amount or entry["compare_at_price"] != variant["price"]
                or entry["price_adjustments"] != [{"position": 1, "price": amount}]):
            raise ValueError("inconsistent or multi-stage delivery price")
        seen.add(key)
        prices.setdefault((label, amount), []).append(interval)
    if seen != index.keys():
        raise ValueError("incomplete variant plan coverage")
    return [dict(plan=label, per_delivery_aud=f"{amount // 100}.{amount % 100:02d}", frequencies=intervals)
            for (label, amount), intervals in prices.items()]


def variant(handle, title, key, item, match, plan_index):
    if not match or item["price_currency"] != "AUD":
        raise ValueError("inconsistent variants or missing AUD currency")
    price = money(item["price"])
    label = required(item["title"])
    if (int(price.replace(".", "")) != required(match["price"], int)
            or match["title"] != label or match["sku"] != item["sku"]
            or match["barcode"] != item["barcode"]):
        raise ValueError("storefront price or variant identity disagrees with product feed")
    barcode = item["barcode"]
    barcode = None if barcode in ("", None) else required(barcode)
    compare = item.get("compare_at_price")
    if compare == "":  # The product feed uses an empty string where Ajax uses null.
        compare = None
    if compare is not None:
        compare = money(compare)
        if int(compare.replace(".", "")) != required(match["compare_at_price"], int):
            raise ValueError("compare-at prices disagree")
    elif match.get("compare_at_price") is not None:
        raise ValueError("missing compare-at price in product feed")
    return dict(title=title, variant=label, sku=required(item["sku"]), barcode=barcode,
                one_time_aud=price, compare_at_aud=compare, autoship=recurring(match, plan_index),
                storefront_available=required(match["available"], bool),
                updated_at=None,
                url=f"{BASE}/products/{handle}?variant={key}")


def by_id(items, source, skipped):
    if len(required(items, list)) >= 250:
        raise ValueError("possibly capped variant list")
    index = {}
    for pos, item in enumerate(items, 1):
        if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] <= 0:
            skipped.append(dict(omission(item, pos, f"invalid {source} variant ID"), source=source))
            continue
        index.setdefault(item["id"], []).append((pos, item))
    return index


def variants(handle, product, ajax, skipped=None):
    # The product feed gives dollars and currency. Ajax gives cents and availability.
    if product["handle"] != handle or ajax["handle"] != handle or (
        required(product["id"], int) != required(ajax["id"], int)
    ):
        raise ValueError("different product returned")
    title = required(product["title"])
    plan_index = plans(ajax)
    if skipped is None:
        skipped = []
    feed = by_id(product["variants"], "product", skipped)
    store = by_id(ajax["variants"], "storefront", skipped)
    rows = []
    # Keep product order and account for IDs present in just one feed.
    for key in dict.fromkeys([*feed, *store]):
        details, matches = feed.get(key, []), store.get(key, [])
        pos, item = (details or matches)[0]
        try:
            if len(details) != 1 or len(matches) != 1:
                raise ValueError(f"missing or duplicate variant ID {key}")
            rows.append(variant(handle, title, key, item, matches[0][1], plan_index))
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            source = "product" if details else "storefront"
            skipped.append(dict(omission(item, pos, exc), source=source))
    return rows


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument, help_text in (
        ("search", "query", "up to five product suggestions"),
        ("product", "handle", "check variants using a search handle"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument(argument)
        if name == "product":
            command.add_argument("--code", help="exact SKU or barcode in this product")
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "vet-n-pet DIRECT", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        skipped = []
        if args.command == "search":
            query = args.query.strip()
            if not 1 <= len(query) <= 100 or not plain(query):
                raise InputError("enter a keyword of 1–100 characters")
            # Keep the storefront's original ranking unless it explicitly lists no suggestions.
            terms = [query]
            if plain(query) != query.casefold():
                terms.append(plain(query))
            for term in terms:
                url = BASE + "/search/suggest.json?" + urlencode({
                    "q": term, "resources[type]": "product", "resources[limit]": LIMIT})
                rows = suggestions(fetch(url), skipped)
                if rows or skipped:
                    break
            info = dict(meta(), total=None, paging_complete=False,
                        scope="Suggestions only. No source date or catalogue total supplied.")
            if not rows and not skipped:
                info["scope"] += " No suggestions listed. Availability unknown."
        else:
            if not HANDLE.fullmatch(args.handle):
                raise InputError("use a product handle from search")
            if args.code is not None and not 1 <= len(args.code.strip()) <= 100:
                raise InputError("enter a product code of 1–100 characters")
            root = BASE + "/products/" + args.handle
            url = root + ".json"
            product = fetch(url)["product"]
            detail = meta()
            url = root + ".js"
            rows = variants(args.handle, product, fetch(url), skipped)
            count = len(rows)
            scope = ("Listed variants only. Product, stock and Auto-ship update times unknown. "
                     "Future prices may change. Shipping and eligibility unknown.")
            if args.code is not None:
                rows = [r for r in rows if args.code.strip() in (r["sku"], r["barcode"])]
                if not rows and not skipped:
                    raise InputError("No matching SKU or barcode in this product.")
                if rows:
                    scope = "Exact code match. " + scope
            info = dict(detail, latest_data=None, storefront_source=meta(),
                        total=len(rows), variants_checked=count, paging_complete=True, scope=scope)
        info.update(returned=len(rows), partial=bool(skipped) or args.command == "search",
                    skipped_count=len(skipped), skipped=skipped)
        if skipped and not rows:
            return error_envelope(6, "No verified match in incomplete storefront data", info)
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
        if info["skipped"]:
            print("Partial. Skipped", info["skipped_count"], info["skipped"])
        for row in result["results"]:
            if "handle" in row:
                print(row["title"], row["handle"], row["url"])
                if row["storefront_available"] is not None:
                    print("  Product availability flag", row["storefront_available"])
                continue
            print(f"{row['title']} • {row['variant']} ({row['sku']}) barcode {row['barcode'] or 'unknown'}")
            print(f"  One-time AUD {row['one_time_aud']} • online available flag {row['storefront_available']}")
            if row["compare_at_aud"] is not None:
                print("  Compare-at AUD", row["compare_at_aud"])
            for plan in row["autoship"]:
                print(f"  {plan['plan']} AUD {plan['per_delivery_aud']} per delivery • {', '.join(plan['frequencies'])}")
            if not row["autoship"]:
                print("  No Auto-ship plan listed")
            print(f"  {row['url']}")
        print(TERMS)
        print(f"{info['source_url']} retrieved {info['retrieved_at']}")
        if "storefront_source" in info:
            source = info["storefront_source"]
            print(f"{source['source_url']} retrieved {source['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
