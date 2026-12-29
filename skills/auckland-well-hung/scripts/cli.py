#!/usr/bin/env python3
"""Read Well Hung Milford online prices and stock flags by product option."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "wellhung.nz"
URL = "https://wellhung.nz/wp-json/wc/store/v1/products"
TERMS = "https://wellhung.nz/terms-conditions/"
FIELDS = ("id,name,parent,type,variation,permalink,prices,price_html,is_in_stock,"
          "is_on_backorder,is_purchasable,on_sale,variations,is_password_protected")
FLAGS = ("is_in_stock", "is_on_backorder", "is_purchasable", "on_sale")
WARNING = ("Undated online catalogue. Prices may change without notice. Keep the published price label. "
           "Stock flags do not confirm store inventory, pickup, delivery or order acceptance.")
SIZE = 100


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


def require(condition):
    if not condition:
        raise ValueError("Unverified store data")


def text(value):
    require(isinstance(value, str))
    value = " ".join(html.unescape(value).split())
    require(value and "\ufffd" not in value and "\x1b" not in value)
    return value


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000,
        accept="application/json,*/*", expect_json=True)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.netloc.lower().removesuffix(":443") != requested.netloc
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(received.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or search")
    return json.loads(body)


def listing(variations, details=False):
    items, sources = [], []
    total = None
    for page in range(1, 21):
        params = dict(_envelope=1, per_page=SIZE, page=page, orderby="id", order="asc", _fields=FIELDS)
        if variations:
            params["type"] = "variation"
        elif details:
            params["_fields"] += ",short_description"
        url = URL + "?" + urlencode(params, safe=",")
        data = fetch(url)
        sources.append(url)
        status = data.get("status") if isinstance(data, dict) else None
        if status in (401, 403, 429):
            raise nzfetch.Blocked(f"Store denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"Store unavailable ({status})")
        body, headers = data["body"], data["headers"]
        count, pages = headers["X-WP-Total"], headers["X-WP-TotalPages"]
        require(data["status"] == 200 and isinstance(body, list) and type(count) is int and count >= 0
                and type(pages) is int and pages == (count + SIZE - 1) // SIZE
                and (total is None or total == count) and len(body) == min(SIZE, count - len(items)))
        require(not data.get("error") and not data.get("next"))
        total = count
        items.extend(body)
        if page >= pages:
            for key, value in headers.items():
                if key.casefold() == "link":
                    require(not re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\s|["']?)next\b""", value, re.I))
            require(len(items) == total)
            return items, sources
    raise ValueError("Unfinished catalogue")


def identifier(item):
    value = item["id"]
    require(type(value) is int and value > 0)
    return value


def offer(product, item):
    title = text(product["name"])
    link = product["permalink"]
    require(re.fullmatch(r"https://wellhung\.nz/product/[a-z0-9-]+/", link)
            and item["is_password_protected"] is False and text(item["name"]) == title)
    option = None
    if item is not product:
        require(item["type"] == "variation" and type(item["parent"]) is int and item["parent"] == product["id"]
                and isinstance(item["permalink"], str)
                and item["permalink"].partition("?")[0] == link)
        option = text(item["variation"])
    prices = item["prices"]
    require(prices["currency_code"] == "NZD" and prices["currency_minor_unit"] == 2
            and prices["price_range"] is None and re.fullmatch("[0-9]{1,12}", prices["price"])
            and all(type(item[key]) is bool for key in FLAGS))
    dollars, cents = divmod(int(prices["price"]), 100)
    price = f"{dollars}.{cents:02d}"
    visible = re.sub(r"<(del|s|strike)\b[^>]*>.*?</\1>", "", item["price_html"], flags=re.I | re.S)
    label = text(re.sub(r"<[^>]*>", "", visible))
    # Gift cards show a catalogue minimum even on higher value options.
    require(("$" + price + " incl GST") in label or re.fullmatch(r"Start from \$[0-9]+\.[0-9]{2}", label))
    return dict(name=title, product_id=product["id"], url=link, option=option,
                variation_id=item["id"] if option else None, price_nzd=price, price_label=label,
                **{k: item[k] for k in FLAGS})


def parse(products, variants):
    if not products:
        require(not variants)
        return [], []
    ids = Counter(x["id"] for items in (products, variants) for x in items
                  if isinstance(x, dict) and type(x.get("id")) is int)
    index = {x["id"]: x for x in variants if isinstance(x, dict) and type(x.get("id")) is int}
    rows, skipped, expected = [], [], set()
    for i, product in enumerate(products, 1):
        name = f"Product {i}"
        try:
            require(product["is_password_protected"] is False)
            name = text(product["name"])
            require(ids[identifier(product)] == 1 and product["parent"] == 0)
            if product["type"] == "simple":
                require(product["variations"] == [])
                rows.append(offer(product, product))
                continue
            options = product["variations"]
            require(product["type"] == "variable" and isinstance(options, list) and options)
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        references = Counter(o["id"] for o in options if isinstance(o, dict) and type(o.get("id")) is int)
        for j, option in enumerate(options, 1):
            try:
                key = identifier(option)
                expected.add(key)
                require(ids[key] == references[key] == 1)
                rows.append(offer(product, index[key]))
            except (ValueError, KeyError, TypeError):
                skipped.append(f"{name} (option {j})")
    for i, item in enumerate(variants, 1):
        try:
            require(identifier(item) in expected)
        except (ValueError, KeyError, TypeError):
            skipped.append(f"Unmatched variation record {i}")
    require(rows)
    return rows, skipped


def join_terms(value):
    value = re.sub(r"\brib eye\b", "ribeye", value)
    return re.sub(r"(?<=\d) (kg|g|ml)\b", r"\1", value)


MEASURE = re.compile(r"(?<![\d.])\d+(?:\.\d+)?(?:kg|g|ml)\b")


def matches_offer(fragment, row):
    # Each option stands alone. Never combine terms from sibling variations.
    if not fragment:
        return True
    name, option = plain(row["name"]), plain(row["option"])
    if not any(c.isdigit() for c in fragment) and (fragment in name or fragment in option):
        return True
    query, name, option = map(join_terms, (fragment, name, option))
    if query in (name, option):
        return True
    # "Up to 6 bones" is the product maximum. The actual count is in
    # "Bone In: 2, Age: ..." and can differ for every option.
    if option.startswith("bone in:") and "up to" not in query:
        name = re.sub(r"\bup to \d+ bones\b", "bones", name)
    # A parent title may list multiple sizes. For a single requested weight
    # prefer the variation's printed size over an endpoint in the title.
    sizes = MEASURE.findall(query)
    if len(sizes) == 1 and MEASURE.search(option) and sizes[0] not in MEASURE.findall(option):
        return False
    # Retain fragments such as "200g ea" without matching 200g in 1200g.
    phrase = re.escape(query)
    if query[0].isdigit():
        phrase = r"(?<![\d.])" + phrase
    if query[-1].isdigit():
        phrase += r"(?!\d|\.\d)"
    if re.search(phrase, name) or re.search(phrase, option):
        return True
    unit = join_terms(plain(row["price_label"].partition("/")[2]))
    fields = " ".join((name, option, unit))
    for word in query.split():
        if any(c.isdigit() for c in word):
            # Keep 500g distinct from 1500g and 1kg from 1.1kg.
            pattern = r"(?<![\d.])" + re.escape(word) + r"(?!\d|\.\d|(?:kg|g|ml)\b)"
        else:
            pattern = r"(?<!\w)" + re.escape(word) + r"s?(?!\w)"
        if not re.search(pattern, fields):
            return False
    return True


def add_details(rows, products, skipped):
    descriptions = {}
    wanted = {r["product_id"] for r in rows}
    for product in products:
        if not isinstance(product, dict) or type(product.get("id")) is not int or product["id"] not in wanted:
            continue
        raw = product.get("short_description")
        try:
            if raw:
                # Preserve list boundaries without passing through HTML markup.
                body = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", raw, flags=re.I | re.S)
                lines = []
                for block in re.split(r"</?(?:p|li|br)\b[^>]*>", body, flags=re.I):
                    line = re.sub(r"<[^>]*>", " ", block)
                    if html.unescape(line).strip():
                        lines.append(text(line))
                descriptions[product["id"]] = "\n".join(lines) or None
        except (ValueError, TypeError):
            skipped.append(text(product["name"]) + " (description)")
    for row in rows:
        row["product_description"] = descriptions.get(row["product_id"])


def metadata():
    return provenance(URL, "Well Hung Artisan Butchery", licence="No open licence found. " + TERMS)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Product name, option or combined search terms")
    parser.add_argument("--details", action="store_true", help="Include the product's short description")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        q = plain(opts.query)
        if opts.query is not None and not q:
            raise Invalid("Supply a product or option name")
        products, sources = listing(False, opts.details)
        variants, extra = listing(True)
        rows, skipped = parse(products, variants)
        matches = [r for r in rows if matches_offer(q, r)]
        if opts.details:
            add_details(matches, products, skipped)
        meta = dict(metadata(), source_pages=sources + extra, latest_data=None, currency="NZD",
                    gst_included=True, products=len(products), variations=len(variants), total=len(rows),
                    returned=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=WARNING)
        if not products:
            meta["warning"] += " No products listed. Availability unknown."
        elif not matches:
            return error_envelope(6 if skipped else 2, "No verified product or option matches. Availability unknown.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              metadata(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError):
        return error_envelope(6, "Cannot verify the product list, prices or pagination.", metadata())


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        if "total" in meta:
            print("{returned} of {total} verified listings | NZD including GST | all pages read".format(**meta))
            print(meta["warning"])
        if meta.get("partial"):
            print(f"Partial. Skipped {meta['skipped_count']}:", ", ".join(meta["skipped"]))
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        described = set()
        for row in data["results"]:
            print(row["name"], row["option"] or "", "NZD", row["price_nzd"], "|", row["price_label"])
            print("  In stock {is_in_stock} | On backorder {is_on_backorder} | Purchasable {is_purchasable} | "
                  "On sale {on_sale} | {url}".format(**row))
            if row.get("product_description") and row["product_id"] not in described:
                print("  Product description", row["product_description"], sep="\n")
                described.add(row["product_id"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
