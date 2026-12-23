#!/usr/bin/env python3
"""Read Kathmandu Australia predictive suggestions and storefront variants."""
import argparse
from datetime import datetime, timezone, timedelta
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.kathmandu.com.au"
BASE = "https://" + HOST
LIMIT = 5
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
TERMS = "Kathmandu website terms apply. No commercial use without written permission."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    if "/products/" in url and not url.endswith(".json"):
        return nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=10, max_bytes=4_000_000)
    return nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=10, max_bytes=2_000_000)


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


def suggestions(data):
    items = data["resources"]["results"]["products"]
    if items == []:
        raise InputError("No suggestions returned. Try another keyword.")
    rows = []
    for item in required(items, list):
        handle = required(item["handle"])
        if not HANDLE.fullmatch(handle):
            raise ValueError("unexpected product handle")
        low, high = money(item["price_min"]), money(item["price_max"])
        if int(low.replace(".", "")) > int(high.replace(".", "")):
            raise ValueError("inverted price range")
        rows.append(dict(title=required(item["title"]), handle=handle,
                         url=BASE + "/products/" + handle, min_aud=low, max_aud=high))
    if len(rows) > LIMIT or len({r["handle"] for r in rows}) != len(rows):
        raise ValueError("unexpected or duplicate suggestions")
    return rows


def timestamp(value):
    date = datetime.fromisoformat(required(value).replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise ValueError("missing timestamp offset")
    if date > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("future storefront update")
    return value


def offers(page, root):
    # A group can include other colours, each on its own product URL.
    documents = re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)
    matches = {}
    for raw in documents:
        data = json.loads(raw, parse_float=Decimal)
        if not isinstance(data, dict) or data.get("@type") not in ("Product", "ProductGroup"):
            continue
        if data["url"] != root:
            raise ValueError("unexpected product page")
        entries = data["hasVariant"] if data["@type"] == "ProductGroup" else [data]
        for entry in required(entries, list):
            offer = entry["offers"]
            url = required(offer["url"])
            if not url.startswith(root + "?variant="):
                continue
            if url in matches or offer["priceCurrency"] != "AUD" or offer["@type"] != "Offer":
                raise ValueError("duplicate or invalid offer")
            state = required(offer["availability"])
            if not re.fullmatch("https://schema[.]org/[A-Za-z]+", state):
                raise ValueError("invalid availability")
            matches[url] = (required(entry["sku"]), Decimal(offer["price"]), state.rsplit("/", 1)[1])
    return matches


def variants(handle, product, page):
    if product["handle"] != handle:
        raise ValueError("different product returned")
    title = required(product["title"])
    root = BASE + "/products/" + handle
    index = offers(page, root)
    if len(index) >= 250:
        raise ValueError("possibly capped variant list")
    rows = []
    for item in required(product["variants"], list):
        key = required(item["id"], int)
        url = f"{root}?variant={key}"
        sku, amount, state = index.pop(url)
        price = money(item["price"])
        if item["price_currency"] != "AUD" or sku != item["sku"] or Decimal(price) != amount:
            raise ValueError("price, SKU or currency disagrees with product page")
        rows.append(dict(title=title, variant=required(item["title"]), sku=sku,
                         price_aud=price, availability=state,
                         updated_at=timestamp(item["updated_at"]), url=url))
    if index:
        raise ValueError("incomplete product feed")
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
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Kathmandu Pty Limited", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            query = args.query.strip()
            if not 1 <= len(query) <= 100:
                raise InputError("enter a keyword of 1–100 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
            rows = suggestions(fetch(url))
            info = dict(meta(), total=None, paging_complete=False,
                        scope="Suggestions only. No source date or catalogue total supplied.")
        else:
            if not HANDLE.fullmatch(args.handle):
                raise InputError("use a product handle from search")
            root = BASE + "/products/" + args.handle
            url = root + ".json"
            product = fetch(url)["product"]
            updated = timestamp(product["updated_at"])
            detail = meta()
            url = root
            rows = variants(args.handle, product, fetch(url))
            info = dict(detail, latest_data=updated, availability_source=meta(),
                        total=len(rows), paging_complete=True, scope="Listed variant offers. Stock freshness unknown.")
        info["returned"] = len(rows)
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if isinstance(exc, nzfetch.UnexpectedReply) and "HTTP 404" in str(exc):
            return error_envelope(6, f"Source not found (HTTP 404). Check the handle. {exc}", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError, InvalidOperation) as exc:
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
        for row in result["results"]:
            if "sku" in row:
                label = f"{row['variant']} ({row['sku']}) updated {row['updated_at']}"
                price = row["price_aud"]
            else:
                label = row["handle"]
                price = row["min_aud"] + "–" + row["max_aud"]
            state = row.get("availability", "availability unknown")
            print(f"{row['title']} • {label} • AUD {price} • {state}\n  {row['url']}")
        print(f"{info['source_url']} retrieved {info['retrieved_at']}")
        if "availability_source" in info:
            source = info["availability_source"]
            print(f"Product updated {info['latest_data']}")
            print(f"{source['source_url']} retrieved {source['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
