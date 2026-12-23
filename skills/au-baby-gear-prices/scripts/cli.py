#!/usr/bin/env python3
"""Read Australian baby gear listings from two retailers, in sequence."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SHOPS = (("Baby Village", "www.babyvillage.com.au"), ("Baby Kingdom", "www.babykingdom.com.au"))
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
LIMIT = 5


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or invalid text")
    return value.strip()


def dated(value):
    stamp = datetime.fromisoformat(text(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("Invalid product record timestamp")
    return value


def suggestions(base, data):
    products = data["resources"]["results"]["products"]
    if not isinstance(products, list) or len(products) > LIMIT:
        raise ValueError("Unexpected suggestions")
    rows = []
    for product in products:
        handle = text(product["handle"])
        if not HANDLE.fullmatch(handle):
            raise ValueError("Unexpected suggestion handle")
        rows.append(dict(title=text(product["title"]), handle=handle, url=base + handle))
    if len({r["handle"] for r in rows}) != len(rows):
        raise ValueError("Duplicate suggestions")
    return rows


def variants(base, handle, data):
    product = data["product"]
    items = product["variants"]
    if product["handle"] != handle or not isinstance(items, list) or not 1 <= len(items) < 250:
        raise ValueError("Wrong product, empty or potentially capped variant list")
    rows = []
    ids = set()
    for item in items:
        key = item["id"]
        if type(key) is not int or key <= 0 or key in ids or item["product_id"] != product["id"]:
            raise ValueError("Invalid variant identity")
        ids.add(key)
        price = text(item["price"])
        if item["price_currency"] != "AUD" or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price):
            raise ValueError("Expected an AUD amount with cents")
        code = item["barcode"]
        sku = item["sku"]
        rows.append(dict(title=text(product["title"]), variant=text(item["title"]),
                         sku=None if sku in (None, "") else text(sku),
                         barcode=None if code in (None, "") else text(code),
                         price_aud=price, updated_at=dated(item["updated_at"]),
                         url=f"{base}{handle}?variant={key}"))
    return rows, dated(product["updated_at"])


def mark_codes(left, right):
    # A shared identifier can also appear on a bundle or more than one colour.
    for rows, others in ((left, right), (right, left)):
        seen = {r["barcode"] for r in others if r["barcode"]}
        for row in rows:
            code = row["barcode"]
            row["shared_barcode"] = code in seen if code and re.fullmatch(r"[0-9]{8,14}", code) else None


def run(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search")
    search.add_argument("query")
    compare = commands.add_parser("compare")
    compare.add_argument("village_handle")
    compare.add_argument("kingdom_handle")
    for command in (search, compare):
        command.add_argument("--json", action="store_true")
    shop, host = SHOPS[0]
    url = f"https://{host}/"
    try:
        args = parser.parse_args(argv)
        finding = args.command == "search"
        if finding:
            query = args.query.strip()
            if not 1 <= len(query) <= 100:
                raise Invalid("Use 1 to 100 characters")
            path = "search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
        else:
            handles = [args.village_handle, args.kingdom_handle]
            if not all(HANDLE.fullmatch(h) for h in handles):
                raise Invalid("Enter the Baby Village handle followed by the Baby Kingdom handle")
        sources, groups = [], []
        for i, (shop, host) in enumerate(SHOPS):
            base = f"https://{host}/products/"
            url = f"https://{host}/{path}" if finding else base + handles[i] + ".json"
            data = nzfetch.fetch_json(url, allowed_hosts=[host], timeout=12, max_bytes=2_000_000)
            source = provenance(url, shop)
            if finding:
                rows = suggestions(base, data)
            else:
                rows, source["latest_data"] = variants(base, handles[i], data)
            source["returned"] = len(rows)
            sources.append(source)
            groups.append([dict(row, shop=shop) for row in rows])
        if finding:
            if not any(groups):
                raise Invalid("No suggestions from either store. Try a different keyword.")
            note = "Partial suggestions only. No total or date supplied. A missing result leaves availability unknown."
        else:
            mark_codes(*groups)
            note = ("Listed variants only. AUD including GST, excluding checkout extras. Price freshness unknown. "
                    "A shared barcode does not verify equivalent bundles or contents. Stock unknown.")
        all_rows = groups[0] + groups[1]
        meta = provenance(sources[0]["source_url"], "Baby Village and Baby Kingdom")
        meta.update(sources=sources, returned=len(all_rows), total=None if finding else len(all_rows),
                    paging_complete=not finding, scope=note)
        return result_envelope(all_rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, shop))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, shop), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Unexpected store data: {exc}", provenance(url, shop))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["meta"]["publisher"], data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["scope"])
        for src in info["sources"]:
            print(src["publisher"], src["returned"], "returned", src["source_url"], "retrieved", src["retrieved_at"])
            if "latest_data" in src:
                print("Product updated", src["latest_data"])
        for row in data["results"]:
            print(row["shop"], row["title"], row["url"])
            if "handle" in row:
                print("  Handle", row["handle"])
            else:
                match = {True: "yes", False: "no", None: "unknown"}[row["shared_barcode"]]
                print(" ", row["variant"], "AUD", row["price_aud"], "SKU", row["sku"] or "unknown",
                      "barcode", row["barcode"] or "unknown", "shared", match, "updated", row["updated_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
