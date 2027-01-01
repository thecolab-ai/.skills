#!/usr/bin/env python3
"""Check Scott Seafood NZ prices by pack or option in one collection."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "scottseafood-orders.co.nz"
BASE = "https://" + HOST
COLLECTIONS = {"fresh": "fresh-products", "frozen-whole": "frozen-whole-fish",
               "frozen-fillets": "frozen-fillets-steaks", "frozen-shellfish": "frozen-shellfish"}
NOTE = ("NZD per listed option. Collection names can differ from product titles. "
        "Online flags only. No guarantee of pickup, delivery or counter stock. "
        "Feed timestamps can be request times. Product update dates unknown.")
CONFLICT = "Stock unknown. Store filters and variant counts could not be reconciled."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def collection(page):
    if ('</html>' not in page or '\ufffd' in page or
            re.findall(r'Shopify\.currency = (.*?);', page) != ['{"active":"NZD","rate":"1.0"}']):
        raise ValueError("Incomplete page or unexpected currency")
    body = re.sub(r"(?is)<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page)
    count, = re.findall(r'data-live-announce>(\d+) products?</span>', body)
    if not 0 <= int(count) < 250:
        raise ValueError("Feed may need paging")
    if int(count) == 0:
        # Empty collections omit the stock filters altogether.
        if (re.findall(r'>([0-9]+) products?</span>', body) != ["0", "0"]
                or len(re.findall(r'<p\b[^>]*>No products found\.</p>', body)) != 1
                or re.search(r"""rel\s*=\s*['"]?next|href=['"]/products/|[?&]page=|unable to load|maintenance""", body, re.I)
                or re.search(r"\b(?:in stock|out of stock|unavailable)\b", clean(body), re.I)):
            raise ValueError("Unverified empty collection")
        counts = (0, 0)
    else:
        stock = r"(?:\(Unavailable\) )?\((\d+)\)"
        counts, = re.findall("In stock " + stock + " Out of stock " + stock, clean(body))
    notices = re.findall(r'<aside[^>]*aria-label="Holiday ordering notice">(.*?)</aside>', body, re.S)
    if "Holiday ordering notice" in body and (len(notices) != 1 or not clean(notices[0])):
        raise ValueError("Cannot read holiday notice")
    return int(count), list(map(int, counts)), clean(notices[0]) if notices else None


def parse(data, count, counts):
    products = data["products"]
    if (not isinstance(products, list) or len(products) != count
            or (not count and (any(counts) or data != {"products": []}))):
        raise ValueError("Store and feed product totals differ")
    handles = Counter(p["handle"] for p in products if isinstance(p, dict) and isinstance(p.get("handle"), str))
    ids = Counter(v["id"] for p in products if isinstance(p, dict) and isinstance(p.get("variants"), list)
                  for v in p["variants"] if isinstance(v, dict) and type(v.get("id")) is int)
    rows, skipped = [], []
    stock_counts = [0, 0]
    stock_unknown = False
    now = datetime.now(timezone.utc)
    for i, product in enumerate(products, 1):
        name = f"product {i}"
        try:
            handle, title = product["handle"], product["title"]
            if isinstance(title, str):
                name += f" ({title})"
            options, variants = product["options"], product["variants"]
            if (not re.fullmatch(r"[a-z0-9-]+", handle) or handles[handle] != 1 or not title.strip()
                    or not isinstance(variants, list) or not variants
                    or not isinstance(options, list) or not 1 <= len(options) <= 3):
                raise ValueError
            allowed = []
            for option in options:
                values = option["values"]
                if not isinstance(values, list) or not values or not all(v.strip() for v in values):
                    raise ValueError
                allowed.append(set(values))
        except (KeyError, TypeError, ValueError, AttributeError):
            skipped.append(name)
            stock_unknown = True
            continue

        labels = Counter(v["title"] for v in variants if isinstance(v, dict) and isinstance(v.get("title"), str))
        flags = set()
        seen = [set() for _ in options]
        identified = 0
        for j, v in enumerate(variants, 1):
            ident = f"{name} variant {j}"
            if isinstance(v, dict) and isinstance(v.get("title"), str):
                ident += f' ({v["title"]})'
            try:
                flag = v["available"]
                if type(flag) is not bool:
                    raise ValueError
                flags.add(flag)
                label = v["title"]
                parts = [v[f"option{k+1}"] for k in range(len(options))]
                if label != " / ".join(parts) or any(x not in a for x, a in zip(parts, allowed)):
                    raise ValueError
                # Count pack coverage independently of price and timestamp errors.
                for selected, value in zip(seen, parts):
                    selected.add(value)
                identified += 1
                vid, price = v["id"], v["price"]
                if (type(vid) is not int or vid <= 0 or ids[vid] != 1 or labels[label] != 1
                        or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price) or price == "0.00"):
                    raise ValueError
                stamp = datetime.fromisoformat(v["updated_at"])
                if stamp.tzinfo is None or stamp > now + timedelta(minutes=5):
                    raise ValueError
                compare = v.get("compare_at_price")
                if not isinstance(compare, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", compare):
                    compare = None
                rows.append(dict(product=title, option=None if label == "Default Title" else label,
                                 price_nzd=price, compare_at_price_nzd=compare, available=flag,
                                 updated_at=v["updated_at"], url=f"{BASE}/products/{handle}?variant={vid}"))
            except (KeyError, TypeError, ValueError, OverflowError):
                skipped.append(ident)
                if not isinstance(v, dict) or type(v.get("available")) is not bool:
                    stock_unknown = True
        if seen != allowed:
            # A damaged variant can account for at most one absent value per option.
            gaps = max(len(a - s) for a, s in zip(allowed, seen))
            if gaps > len(variants) - identified:
                skipped.append(name + " missing options")
            stock_unknown = True
        # Mixed products count once on each side of the storefront stock filter.
        stock_counts[0] += True in flags
        stock_counts[1] += False in flags
    conflict = stock_unknown or counts != stock_counts
    if conflict:
        for row in rows:
            row["available"] = None
    return rows, conflict, skipped


def matches(row, term, title_only=False):
    # Keep partial title searches, and allow pack words alongside the fish name.
    title, option = plain(row["product"]), plain(row["option"])
    if title_only:
        return term in title
    if not term:
        return True
    # Avoid matching 50g inside 250g, or 1kg inside 1.1kg.
    pattern = (r"(?<![0-9.])" if term[0].isdigit() else "") + re.escape(term)
    if re.search(pattern, title) or re.search(pattern, option):
        return True

    def words(text):
        text = re.sub(r"(?<=\d) +(kg|g)\b", r"\1", text)
        return re.findall(r"\d+(?:\.\d+)?[a-z]*|[^\W\d_]+", text)

    wanted = words(term)
    return bool(wanted) and not (Counter(wanted) - Counter(words(title + " " + option)))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", choices=COLLECTIONS)
    parser.add_argument("--search", help="product title or pack option keywords")
    parser.add_argument("--title-only", action="store_true", help="match a substring of the product title only")
    parser.add_argument("--stock", choices=("in", "out"))
    parser.add_argument("--json", action="store_true")
    url = BASE + "/collections/fresh-products"

    skipped = []

    def meta():
        return dict(provenance(url, "Scott Seafood"), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)

    try:
        args = parser.parse_args(argv)
        url = BASE + "/collections/" + COLLECTIONS[args.collection]
        term = plain(args.search)
        if args.search is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply a product name")
        request = dict(allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000)
        raw, _, final = nzfetch.fetch_bytes(url, **request)
        if final != url:
            raise ValueError("Redirect changed the collection")
        count, counts, notice = collection(raw.decode("utf-8"))
        feed = url + "/products.json?limit=250"
        raw, _, final = nzfetch.fetch_bytes(feed, accept="application/json,*/*", expect_json=True, **request)
        if final != feed:
            raise ValueError("Redirect changed the collection feed")
        data = json.loads(raw.decode("utf-8"))
        all_rows, conflict, skipped = parse(data, count, counts)
        if count and not all_rows:
            raise ValueError("No verifiable options")
        listed = sum(len(p["variants"]) for p in data["products"]
                     if isinstance(p, dict) and isinstance(p.get("variants"), list))
        if args.stock and conflict:
            raise ValueError(CONFLICT)
        rows = [r for r in all_rows if matches(r, term, args.title_only)
                and (not args.stock or r["available"] == (args.stock == "in"))]
        if all_rows and not rows:
            if skipped:
                raise ValueError("No verified match. Some products or options unreadable.")
            raise InputError("No matching seafood. Check collection, title and stock filter.")
        return result_envelope(rows, dict(meta(), total=len(rows), listed=listed, products=count,
                                          paging_complete=True, latest_data=None, currency="NZD",
                                          feed_url=feed, holiday_notice=notice,
                                          note=NOTE + ("" if count else " No products listed. Availability unknown.") + (" " + CONFLICT if conflict else "") +
                                          (" Some feed timestamps are over two days old. Prices and stock may have changed."
                                           if any(datetime.fromisoformat(r["updated_at"]) < datetime.now(timezone.utc) - timedelta(days=2)
                                                  for r in rows) else "")))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Scott Seafood collection: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" not in argv and info["partial"]:
        print("Partial. Skipped", info["skipped_count"], *info["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        print(f"Scott Seafood NZ | {info['total']} of {info['listed']} options | {info['products']} products")
        print(info["note"])
        if info["holiday_notice"]:
            print(info["holiday_notice"])
        for row in data["results"]:
            print(row["product"], row["option"] or "no option listed", "NZD " + row["price_nzd"],
                  *(["compare at NZD " + row["compare_at_price_nzd"]] if row["compare_at_price_nzd"] else []),
                  "available=" + {None: "unknown", True: "yes", False: "no"}[row["available"]],
                  "feed timestamp " + row["updated_at"], row["url"], sep=" | ")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
