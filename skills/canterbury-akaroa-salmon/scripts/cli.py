#!/usr/bin/env python3
"""Find products and all listed options in the Akaroa Salmon online catalogue."""
import argparse
from collections import Counter
import html
import json
import unicodedata
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "akaroasalmon.co.nz"
URL = f"https://{HOST}/products.json"
OWNER = "Akaroa Salmon"
LICENCE = "Akaroa Salmon. No public or commercial use."
SHOP = f"https://{HOST}/collections/all"
NOTE = ("The storefront can regenerate timestamps on request. Product and price update dates are unknown. "
        "Undated shop notice applies separately. Online flags can include backorders. Orders, "
        "physical stock, effective dates, shipping and delivery unknown. Weights may be approximate.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def shop_notice(page, handles, total):
    if not total:
        visible = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
        if re.search(r"""(?:href\s*=\s*['"][^'"]*(?:/products/|[?&]page=)|product-card|unable to load|unavailable|failed to load|maintenance)""", visible, re.I):
            raise ValueError("Inconsistent empty shop")
    else:
        visible = page
    count, = re.findall(r'<span id="ProductCountDesktop">([0-9]+) products?\s*</span>', visible)
    urls = {f"https://{HOST}{link}" for link in re.findall(r'href="(/products/[^"]+)"', page)}
    if ("</html>" not in page or 'Shopify.currency = {"active":"NZD"' not in page
            or int(count) != total or len(urls) != total
            or not all(f"https://{HOST}/products/{handle}" in urls for handle in handles)
            or re.search(r"""rel\s*=\s*['"]next['"]""", page, re.I)):
        raise ValueError("Incomplete shop or changed currency")
    messages = re.findall(r'<p class="announcement-bar__message [^"]*">(.*?)</p>', page, re.S)
    if not messages or len(messages) != page.count('class="announcement-bar__message'):
        raise ValueError("Cannot verify shop notices")
    return [label(" ".join(html.unescape(re.sub("<[^>]+>", " ", m)).split())) for m in messages]


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("Invalid catalogue text")
    return value


def product(row, skipped=None):
    title = label(row["title"])
    pid = row["id"]
    handle = label(row["handle"])
    if type(pid) is not int or pid <= 0 or not re.fullmatch("[a-z0-9-]+", handle):
        raise ValueError("Changed product identifier")
    options, variants = row["options"], row["variants"]
    if (not isinstance(options, list) or not 1 <= len(options) <= 3 or
            not isinstance(variants, list) or not 1 <= len(variants) < 100):
        raise ValueError("Missing or potentially truncated options")
    names = []
    for pos, option in enumerate(options, 1):
        name = label(option["name"])
        if (type(option["position"]) is not int or option["position"] != pos
                or name in names or not isinstance(option["values"], list)
                or not option["values"]):
            raise ValueError("Inconsistent product options")
        allowed = {label(value) for value in option["values"]}
        listed = [v.get(f"option{pos}") for v in variants if isinstance(v, dict)]
        valid = [v for v in listed if isinstance(v, str) and v in allowed]
        if len(allowed.difference(valid)) > len(variants) - len(valid):
            raise ValueError("Truncated variant list")
        names.append(name)

    titles = Counter(v["title"] for v in variants if isinstance(v, dict) and isinstance(v.get("title"), str))
    rows = []
    for pos, variant in enumerate(variants, 1):
        try:
            values = [variant[f"option{i}"] for i in range(1, len(names) + 1)]
            if (type(variant["product_id"]) is not int or variant["product_id"] != pid or
                    type(variant["position"]) is not int or variant["position"] != pos or
                    type(variant["id"]) is not int or variant["id"] <= 0 or type(variant["available"]) is not bool or
                    any(v not in opt["values"] for v, opt in zip(values, options)) or
                    " / ".join(values) != variant["title"] or titles[variant["title"]] != 1 or
                    not re.fullmatch(r"[0-9]+\.[0-9]{2}", label(variant["price"]))):
                raise ValueError("Changed variant, price or availability")
        except (ValueError, KeyError, TypeError):
            if skipped is None:
                raise
            size = variant.get("title") if isinstance(variant, dict) else None
            skipped.append(f"{title} option {pos} ({size or 'unknown size'})")
            continue
        rows.append(dict(id=variant["id"], options=dict(zip(names, values)),
                         price_nzd=variant["price"], available_online=variant["available"],
                         updated_at=None))
    return dict(id=pid, title=title, url=f"https://{HOST}/products/{handle}",
                updated_at=None, variants=rows)


def catalogue_rows(items, skipped):
    products = []
    for i, item in enumerate(items, 1):
        try:
            products.append(product(item, skipped))
        except (ValueError, KeyError, TypeError):
            name = item.get("title") or item.get("handle") if isinstance(item, dict) else None
            skipped.append(f"Product {i} ({name or 'unknown title'})")
    ids = Counter(p["id"] for p in products)
    variants = Counter(v["id"] for p in products for v in p["variants"])
    for p in products:
        if ids[p["id"]] > 1:
            skipped.append(f"{p['title']} (duplicate product {p['id']})")
            continue
        for v in p["variants"]:
            if variants[v["id"]] > 1:
                skipped.append(f"{p['title']} (duplicate variant {v['id']})")
        p["variants"] = [v for v in p["variants"] if variants[v["id"]] == 1]
        if p["variants"]:
            yield p


def grams(number, unit):
    if unit == "kg":
        whole, _, fraction = number.partition(".")
        number = whole + fraction.ljust(3, "0")
    return number.lstrip("0") or "0"


def search_text(text):
    # Keep both ends of a printed range in one token, even with a shared unit.
    def weight(match):
        low, low_unit, high, unit = match.groups()
        if (unit == "g" and "." in high) or (low and (low_unit or unit) == "g" and "." in low):
            return match[0]
        start = grams(low, low_unit or unit) + "to" if low else ""
        return start + grams(high, unit) + "g"

    text = re.sub(r"(\d)\s*[x×]\s*(?=\d)", r"\1x", text.casefold())
    return plain(re.sub(r"(?<![\d.])(?:(\d+(?:\.\d{1,3})?)\s*(k?g)?\s*[-‐‑‒–—―−]\s*)?"
                        r"(\d+(?:\.\d{1,3})?)\s*(k?g)\b", weight, text))


def matches(row, query):
    if not query:
        return True
    terms = search_text(query).split()
    if not any(re.fullmatch(r"[0-9.]+k?g", t) for t in terms) and plain(query) in plain(row["title"]):
        return True

    # Outside a contiguous title fragment, match whole words. Otherwise
    # "skin on" would match "Salmon Skin Off" via the end of "salmon".
    terms = [term.strip("(),") for term in terms]

    def includes(variant):
        text = search_text(" ".join([row["title"], *variant["options"].values()]))
        words = {word.strip("(),") for word in text.split()}
        # A labelled multipack can also be found by the size of one portion.
        words.update(re.findall(r"\b\d+[x×](\d+g)\b", text))
        return all(term and term in words for term in terms)

    row["variants"] = [v for v in row["variants"] if includes(v)]
    return bool(row["variants"])


def same_request(url, final):
    # Query order, equivalent escaping and a closing slash can change on redirect.
    def parts(value):
        u = urlsplit(value)
        return (u.scheme, u.netloc.lower(), u.path.removesuffix("/"),
                sorted(parse_qsl(u.query, keep_blank_values=True, errors="strict")))

    return parts(url) == parts(final)


def fetch(url, *, feed=False, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*" if feed else "*/*", **kwargs)
    if not same_request(url, final):
        raise ValueError("Store redirect changed the catalogue or page")
    return json.loads(body) if feed else body.decode("utf-8")


def lookup(query=None):
    if query is not None and not plain(query.strip()):
        raise Invalid("Enter a product title or omit the filter")
    response = fetch(f"{URL}?limit=250&page=1", feed=True, allowed_hosts={HOST}, timeout=12, max_bytes=2_500_000)
    items = response["products"]
    if not isinstance(items, list) or len(items) >= 250 or (not items and set(response) != {"products"}):
        raise ValueError("Empty or potentially truncated catalogue")
    handles = [item["handle"] for item in items if isinstance(item, dict)
               and isinstance(item.get("handle"), str) and re.fullmatch("[a-z0-9-]+", item["handle"])]
    if len(set(handles)) != len(handles):
        raise ValueError("Repeated catalogue data")
    skipped = []
    catalogue = list(catalogue_rows(items, skipped))
    if items and not catalogue:
        raise ValueError(f"No verifiable products. Skipped {len(skipped)}: {', '.join(skipped)}")
    page = fetch(SHOP, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
    notices = shop_notice(page, handles, len(items))
    rows = [r for r in catalogue if matches(r, query)]
    if items and not rows:
        if skipped:
            raise ValueError(f"No verified match. Skipped {len(skipped)}: {', '.join(skipped)}")
        raise Invalid("No matching online product or size. Omit the filter to list all.")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(latest_data=None, total=len(items), returned=len(rows), paging_complete=True, pages_with_products=int(bool(items)),
                notices=notices, shop_url=SHOP, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                timezone="Pacific/Auckland", warning=NOTE if items else "No products listed. Stock and prices unknown.",
                oldest_update_over_year_old=None)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("title", nargs="?", help="title words and/or printed size")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.title)
    except (ValueError, KeyError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Catalogue unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Catalogue unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} products | Pacific/Auckland | NZD per variant")
        print(SHOP, *meta["notices"], sep=" | ")
        print(meta["warning"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for row in data["results"]:
            print(row["title"], row["url"])
            for v in row["variants"]:
                print(" | ".join(f"{k}={val}" for k, val in v["options"].items()),
                      v["price_nzd"], f"online flag={v['available_online']}", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
