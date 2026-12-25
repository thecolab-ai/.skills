#!/usr/bin/env python3
"""Read Beds4U product suggestions and individual product variants."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "beds4u.co.nz"
BASE = "https://" + HOST
PRODUCT = BASE + "/products/"
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
LIMIT = 10
NOTE = ("NZD online listings. GST included unless stated otherwise. "
        "Stock counts, fulfilment and price update times unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable product text")
    return value.strip()


def available(row):
    if type(row["available"]) is not bool:
        raise ValueError("Unknown availability flag")
    return row["available"]


def cents(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected integer cents")
    return f"{value // 100}.{value % 100:02d}"


def suggestions(data):
    products = data["resources"]["results"]["products"]
    if not products and data != {"resources": {"results": {"products": []}}}:
        raise ValueError("The empty suggestion list came with something else")
    if not isinstance(products, list) or len(products) > LIMIT:
        raise ValueError("Changed suggestion list")
    rows = []
    seen, skipped = set(), []
    for pos, product in enumerate(products, 1):
        try:
            handle = text(product["handle"])
            if not HANDLE.fullmatch(handle) or handle in seen:
                raise ValueError("Invalid or duplicate handle")
            rows.append(dict(title=text(product["title"]), handle=handle, url=PRODUCT + handle))
            seen.add(handle)
        except (ValueError, KeyError, TypeError):
            skipped.append(f"suggestion #{pos}")
    if products and not rows:
        raise ValueError("No verifiable suggestions")
    return rows, skipped


def variants(data, product, handle):
    title = text(data["title"])
    if (data["handle"] != handle or product["handle"] != handle or product["id"] != data["id"]
            or product["title"] != title):
        raise ValueError("Product feeds disagree")
    updated = text(product["updated_at"])
    options = data["options"]
    items = data["variants"]
    if (not isinstance(options, list) or not 1 <= len(options) <= 3
            or not isinstance(items, list) or not items or len(items) >= 250):
        raise ValueError("Missing or possibly truncated options or variants")
    names = [text(opt["name"]) for opt in options]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate option name")
    checks = product["variants"]
    if not isinstance(checks, list) or len(checks) != len(items):
        raise ValueError("Variant counts disagree")
    by_id = {}
    for check in checks:
        if isinstance(check, dict) and type(check.get("id")) is int:
            ident = check["id"]
            by_id[ident] = None if ident in by_id else check
    for index, option in enumerate(options, 1):
        if option["position"] != index or not isinstance(option["values"], list):
            raise ValueError("Changed option order or values")
    rows, skipped, seen = [], [], set()
    for pos, item in enumerate(items, 1):
        ident = item.get("id") if isinstance(item, dict) else None
        try:
            if type(ident) is not int or ident <= 0 or ident in seen:
                raise ValueError("Invalid or duplicate variant")
            values = item["options"]
            if not isinstance(values, list) or len(values) != len(names):
                raise ValueError("Invalid options")
            other = by_id[ident]
            sku = item.get("sku") or None
            price = cents(item["price"])
            comparison = cents(item["compare_at_price"]) if item["compare_at_price"] is not None else None
            if ((other["compare_at_price"] or None) != comparison
                    or (comparison and other["compare_at_price_currency"] != "NZD")):
                raise ValueError("Comparison prices or currencies disagree")
            if (other["product_id"] != product["id"] or other["price_currency"] != "NZD"
                    or other["price"] != price or (other.get("sku") or None) != sku
                    or values != [other[f"option{i}"] for i in range(1, len(names)+1)]
                    or any(v not in opt["values"] for opt, v in zip(options, values))):
                raise ValueError("Variant price, currency, SKU or options disagree")
            rows.append(dict(title=title, sku=text(sku) if sku else None,
                             options=dict(zip(names, map(text, values))), price_nzd=price,
                             compare_at_nzd=comparison, available=available(item),
                             url=PRODUCT + handle + "?variant=" + str(ident)))
            seen.add(ident)
        except (ValueError, KeyError, TypeError):
            skipped.append(f"variant #{pos} (ID {ident if type(ident) is int else 'unknown'})")
    if not rows:
        raise ValueError("No verifiable variants")
    if not skipped:
        for name, option in zip(names, options):
            if set(option["values"]) != {r["options"][name] for r in rows}:
                raise ValueError("Incomplete option values")
        amounts = [i["price"] for i in items]
        if ((min(amounts), max(amounts)) != (data["price_min"], data["price_max"])
                or available(data) != any(r["available"] for r in rows)):
            raise ValueError("Product summary and variants disagree")
    return rows, updated, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    find = commands.add_parser("suggest", allow_abbrev=False, help="up to ten product suggestions")
    find.add_argument("keywords")
    product = commands.add_parser("variants", allow_abbrev=False, help="bed options, price and availability")
    product.add_argument("handle", help="handle from suggest")
    product.add_argument("--size", help="exact Size value, e.g. King Single")
    for command in (find, product):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Beds4U", licence="No open licence. Permission required to copy content.")

    try:
        args = parser.parse_args(argv)
        if args.action == "suggest":
            query = args.keywords.strip()
            if not query or not any(c.isalnum() for c in query) or len(query) > 150:
                raise Invalid("Supply product keywords up to 150 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
        else:
            if not HANDLE.fullmatch(args.handle):
                raise Invalid("Use the product handle from suggest")
            if args.size is not None and not plain(args.size):
                raise Invalid("Supply the full size name")
            url = PRODUCT + args.handle + ".js"
        data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=15, same_page=True))
        if args.action == "suggest":
            rows, skipped = suggestions(data)
            info = dict(meta(), total=None, returned=len(rows), paging_complete=False,
                        note="Suggestions only. No known total, availability or update date.")
        else:
            ajax = url
            url = PRODUCT + args.handle + ".json"
            check = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=15, same_page=True))
            rows, updated, skipped = variants(data, check["product"], args.handle)
            stamp = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("Missing update time zone")
            age = datetime.now(timezone.utc) - stamp
            if age < -timedelta(minutes=5):
                raise ValueError("Product update time is in the future")
            stale = age > timedelta(days=30)
            total = len(rows) + len(skipped)
            if args.size:
                size = plain(args.size)
                rows = [r for r in rows if plain(r["options"].get("Size", "")) == size]
                if not rows:
                    if skipped:
                        raise ValueError(f"No verified {size} match. Partial, skipped {len(skipped)}: {skipped}")
                    raise Invalid(f"No Size value matching {size}. Omit --size for all options.")
            info = dict(meta(), total=total, returned=len(rows), paging_complete=not skipped,
                        availability_source=ajax, latest_data=None, stale=stale, note=NOTE)
            if stale:
                info["note"] += " Partial. Feed over 30 days old. Current prices and availability unknown."
        info.update(partial=bool(skipped or info.get("stale")), skipped_count=len(skipped), skipped=skipped)
        if not rows:
            info["note"] += " No suggestions listed for these keywords. Whether the shop sells a match is unknown."
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 2 if "HTTP 404" in str(exc) and args.action == "variants" else 6
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Beds4U response ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Beds4U", info["returned"], "of", info["total"] or "unknown total")
        print(info["note"])
        if info["skipped"]:
            print("Partial, skipped", info["skipped_count"], ", ".join(info["skipped"]))
        if "latest_data" in info:
            print(info["availability_source"])
        for r in data["results"]:
            if "handle" in r:
                print(r["title"], r["handle"], r["url"], sep=" • ")
            else:
                print(r["title"], "• listed available" if r["available"] else "• listed unavailable")
                print(" • ".join(f"{key} {value}" for key, value in r["options"].items()))
                print("NZD", r["price_nzd"], "• compare at NZD " + r["compare_at_nzd"]
                      if r["compare_at_nzd"] else "• no comparison price", r["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
