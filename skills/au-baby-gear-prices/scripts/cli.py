#!/usr/bin/env python3
"""Read Australian baby gear listings from two retailers, in sequence."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
import unicodedata
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SHOPS = (("Baby Village", "www.babyvillage.com.au"), ("Baby Kingdom", "www.babykingdom.com.au"))
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
LIMIT = 5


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
        raise ValueError("Missing or invalid text")
    return value.strip()


def price(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", value):
        raise ValueError("Expected an amount with cents")
    return value


def read_rows(items, field, kind, parse, skipped):
    # Reject both occurrences of a repeated identifier, even if one looks usable.
    keys = [item.get(field) if isinstance(item, dict) else None for item in items]
    counts = Counter(k for k in keys if type(k) in (str, int))
    rows = []
    for pos, (item, key) in enumerate(zip(items, keys), 1):
        try:
            if type(key) not in (str, int) or counts[key] != 1:
                raise ValueError("Missing or duplicate " + field)
            rows.append(parse(item, pos))
        except (ValueError, KeyError, TypeError) as exc:
            name = item.get("title") if isinstance(item, dict) else None
            if not isinstance(name, str) or not name.strip():
                name = f"{kind} {pos}"
            skipped.append(dict(kind=kind, name=name, position=pos, reason=str(exc)))
    if len(items) > 1 and not rows:
        raise ValueError(f"No verifiable {kind} rows")
    return rows


def suggestions(base, data, skipped):
    products = data["resources"]["results"]["products"]
    if products == [] and data != {"resources": {"results": {"products": []}}}:
        raise ValueError("Unexpected empty suggestions response")
    if not isinstance(products, list) or len(products) > LIMIT:
        raise ValueError("Unexpected suggestions")

    def parse(product, pos):
        handle = text(product["handle"])
        if handle != product["handle"] or not HANDLE.fullmatch(handle):
            raise ValueError("Unexpected suggestion handle")
        row = dict(title=text(product["title"]), handle=handle, url=base + handle)
        if "price_min" in product or "price_max" in product:
            try:
                low, high = price(product.get("price_min")), price(product.get("price_max"))
                if Decimal(low) > Decimal(high):
                    raise ValueError("Reversed price range")
                row.update(price_min=low, price_max=high)
            except ValueError as exc:
                skipped.append(dict(kind="price range", name=row["title"], position=pos, reason=str(exc)))
        return row

    return read_rows(products, "handle", "suggestion", parse, skipped)


def variants(base, handle, data, skipped=None):
    product = data["product"]
    items = product["variants"]
    if (product["handle"] != handle or type(product["id"]) is not int or product["id"] <= 0
            or not isinstance(items, list) or not 1 <= len(items) < 250):
        raise ValueError("Wrong product, empty or potentially capped variant list")
    title = text(product["title"])

    if skipped is None:
        skipped = []

    def parse(item, pos):
        key = item["id"]
        if (type(key) is not int or key <= 0
                or type(item["product_id"]) is not int or item["product_id"] != product["id"]):
            raise ValueError("Invalid variant identity")
        if item["price_currency"] != "AUD":
            raise ValueError("Expected AUD")
        code = item["barcode"]
        sku = item["sku"]
        row = dict(title=title, variant=text(item["title"]),
                   sku=None if sku in (None, "") else text(sku),
                   barcode=None if code in (None, "") else text(code),
                   price_aud=price(item["price"]), updated_at=None, compare_at_price_aud=None,
                   url=f"{base}{handle}?variant={key}")
        if item.get("compare_at_price_currency") == "AUD" and item.get("compare_at_price") is not None:
            try:
                row["compare_at_price_aud"] = price(item["compare_at_price"])
            except ValueError as exc:
                skipped.append(dict(kind="reference price", name=row["variant"], position=pos, reason=str(exc)))
        return row

    return read_rows(items, "id", "variant", parse, skipped)


def mark_codes(left, right, incomplete=(False, False)):
    # A shared identifier can also appear on a bundle or more than one colour.
    for rows, others, unknown in ((left, right, incomplete[1]), (right, left, incomplete[0])):
        seen = {r["barcode"] for r in others if r["barcode"]}
        for row in rows:
            code = row["barcode"]
            shared = None
            if code and re.fullmatch(r"[0-9]{8,14}", code):
                if code in seen:
                    shared = True
                elif not unknown:
                    shared = False
            row["shared_barcode"] = shared


def fetch_store(url, host):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        headers={"User-Agent": "ProductLookupBot/1.0"}, allowed_hosts=[host], timeout=12, max_bytes=2_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return json.loads(body.decode("utf-8"))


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
            query = plain(args.query)
            if not 1 <= len(query) <= 100 or not any(c.isalnum() for c in query):
                raise Invalid("Use 1 to 100 characters")
            path = "search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
        else:
            handles = [args.village_handle, args.kingdom_handle]
            if not all(HANDLE.fullmatch(h) for h in handles):
                raise Invalid("Enter the Baby Village handle followed by the Baby Kingdom handle")
        sources, groups, skipped = [], [], []
        for i, (shop, host) in enumerate(SHOPS):
            base = f"https://{host}/products/"
            url = f"https://{host}/{path}" if finding else base + handles[i] + ".json"
            data = fetch_store(url, host)
            if not isinstance(data, dict) or "error" in data or "errors" in data:
                raise ValueError("Invalid store response")
            source = provenance(url, shop)
            issues = []
            if finding:
                rows = suggestions(base, data, issues)
            else:
                rows = variants(base, handles[i], data, issues)
            skipped.extend(dict(issue, shop=shop) for issue in issues)
            source.update(returned=len(rows), skipped_count=len(issues))
            sources.append(source)
            groups.append([dict(row, shop=shop) for row in rows])
        if skipped and not any(groups):
            raise ValueError("No verifiable rows in incomplete store results")
        if finding:
            note = ("Partial suggestions only. No total or date supplied. A missing result leaves availability unknown. "
                    "Suggestion prices have no currency field. Use compare for verified AUD variant prices.")
            for source in sources:
                if not source["returned"] and not source["skipped_count"]:
                    note += f" No suggestions listed by {source['publisher']}."
        else:
            # An omitted reference amount does not remove a barcode from the comparison.
            missing = Counter(s["shop"] for s in skipped if s["kind"] == "variant")
            mark_codes(*groups, incomplete=[missing[s["publisher"]] for s in sources])
            note = ("Listed variants only. AUD including GST, excluding checkout extras. Variant update times and price freshness unknown. "
                    "A shared barcode does not verify equivalent bundles or contents. Stock unknown.")
        if skipped:
            note += f" Skipped {len(skipped)} unverifiable rows or price fields. Results are incomplete."
        all_rows = groups[0] + groups[1]
        meta = provenance(sources[0]["source_url"], "Baby Village and Baby Kingdom")
        meta.update(sources=sources, returned=len(all_rows), total=None if finding else len(all_rows) + missing.total(),
                    paging_complete=not finding, scope=note, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        return result_envelope(all_rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, shop))
    except nzfetch.FetchError as exc:
        if not finding and exc.status == 404 and not exc.limited:
            return error_envelope(2, f"{shop} product not found. Search for a current handle.",
                                  provenance(url, shop))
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
        for issue in info["skipped"]:
            print("Skipped", issue["shop"], issue["kind"], issue["position"], issue["name"], issue["reason"])
        for row in data["results"]:
            print(row["shop"], row["title"], row["url"])
            if "handle" in row:
                print("  Handle", row["handle"])
                if "price_min" in row:
                    print("  Listed range", row["price_min"], "to", row["price_max"])
            else:
                match = {True: "yes", False: "no", None: "unknown"}[row["shared_barcode"]]
                print(" ", row["variant"], "AUD", row["price_aud"], "SKU", row["sku"] or "unknown",
                      "barcode", row["barcode"] or "unknown", "shared", match)
                if row["compare_at_price_aud"]:
                    print("  Compare-at AUD", row["compare_at_price_aud"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
