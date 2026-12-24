#!/usr/bin/env python3
"""Read The Plant Store NZ collection cards and structured plant offers."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.theplantstore.co.nz"
BASE = "https://" + HOST
ROOT = BASE + "/products/"
SLUG = r"[a-z0-9][a-z0-9-]{0,150}"
PATH = re.compile(SLUG + "(?:/" + SLUG + ")?")
RIGHTS = "© The Plant Store. All rights reserved."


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


def string(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid or empty value")
    return value.strip()


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("missing or ambiguous listing field")
    return string(html.unescape(matches[0]))


def money(raw):
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}", string(raw)):
        raise ValueError("unexpected NZD amount")
    return raw.replace(",", "")


def cards(page):
    if '"currency":"NZD","pageType":"collection"' not in page:
        raise ValueError("not a NZD collection")
    grid = one_grid(page)
    total = int(one(r"data-pager-status>Showing [^<]+ of ([0-9]+) products</p>", grid))
    items = re.findall(r"<product-card [^>]+>(.*?)</product-card>", grid, re.S)
    # The pager only reveals cards already in the page, which are counted against the total below.
    pager = "".join(re.findall(r"<nav class=collection-pager\b.*?</nav>", grid, re.S)[:1])
    path = one(r"<link rel=canonical href=([^ >]+)>", page).removeprefix(BASE)
    if empty_page.next_page(pager) not in (None, path + "?pagination=2"):
        raise ValueError("unexpected next page")
    empty_page.no_next_page(page.replace(pager, "", 1))
    if len(items) != total or grid.count("<product-card ") != total:
        raise ValueError("collection count mismatch or incomplete grid")
    if total == 0:
        if "data-pager-status>Showing 0 – 0 of 0 products</p>" not in grid:
            raise ValueError("inconsistent empty category")
        empty_page.check(page, notice="Showing 0 – 0 of 0 products")
        return []
    rows = []
    for item in items:
        path = one(r'class=product-card__link href=/products/([^ >]+)/ ', item)
        if not PATH.fullmatch(path):
            raise ValueError("unexpected plant path")
        title = one(r'<span role=heading aria-level=3>([^<]+)</span>', item)
        price = money(one(r'data-card-price><span class=price>\$([^<]+)</span>', item))
        label = one(r'data-card-stock>([^<]+)</p>', item)
        rows.append(dict(title=title, path=path, url=ROOT + path + "/",
                         card_price_nzd=price, stock_label=label))
    if len({r["path"] for r in rows}) != total:
        raise ValueError("duplicate product link")
    return rows


def one_grid(page):
    grids = re.findall(r"<results-list [^>]+>(.*?)</results-list>", page, re.S)
    if len(grids) != 1:
        raise ValueError("missing or duplicate collection")
    return grids[0]


def offers(page, url):
    records = [json.loads(raw) for raw in re.findall(
        r'<script type=application/ld\+json>(.*?)</script>', page, re.S)]
    products = [r for r in records if isinstance(r, dict) and r.get("@type") == "Product"]
    if len(products) != 1 or products[0]["url"] != url:
        raise ValueError("missing or different plant")
    product = products[0]
    items = product["offers"]
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list) or not items:
        raise ValueError("missing offers")
    rows = []
    for item in items:
        if item["@type"] != "Offer" or item["priceCurrency"] != "NZD" or item["url"] != url:
            raise ValueError("unrecognised plant offer")
        state = string(item["availability"])
        if not re.fullmatch("https://schema.org/[A-Za-z]+", state):
            raise ValueError("unrecognised availability")
        rows.append(dict(title=string(product["name"]), sku=string(item["sku"]),
                         option=string(item["name"]) if "name" in item else None,
                         price_nzd=money(item["price"]),
                         availability=state.rsplit("/", 1)[1], url=url))
    if len({r["sku"] for r in rows}) != len(rows):
        raise ValueError("duplicate offer SKU")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    collection = commands.add_parser("category", help="read a category by URL slug")
    collection.add_argument("slug")
    collection.add_argument("--name", help="case-insensitive substring of plant name")
    plant = commands.add_parser("plant", help="check the structured offers for one product path")
    plant.add_argument("path")
    for command in (collection, plant):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "The Plant Store", licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        if args.action == "category":
            path = args.slug
            if not re.fullmatch(SLUG, path) or args.name is not None and not plain(args.name):
                raise InputError("use a category slug and a non-blank name filter")
        else:
            path = args.path
            if not PATH.fullmatch(path):
                raise InputError("pass a one- or two-part product path returned by category")
        url = ROOT + path + "/"
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=10, max_bytes=6_000_000, same_page=True)
        if "</html>" not in page or f"<link rel=canonical href={url}>" not in page:
            raise ValueError("incomplete page or different canonical URL")
        info = dict(meta(), updated_at=None, paging_complete=True)
        if args.action == "category":
            rows = cards(page)
            info.update(total=len(rows), scope="All collection cards. Card price may refer to a sold-out size.")
            if not rows:
                info["scope"] += " No products listed. Availability unknown."
            elif args.name:
                rows = [r for r in rows if plain(args.name) in plain(r["title"])]
                if not rows:
                    raise InputError("No matching name in this collection.")
        else:
            rows = offers(page, url)
            selector = page.count("class=variant-row__name>")
            info.update(total=len(rows), scope="Structured offers only. Other supplier prices may exist.",
                        selector_rows=selector, paging_complete=selector == len(rows))
        info["returned"] = len(rows)
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Could not verify The Plant Store page ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['returned']} of {info['total']} • {info['scope']} Source undated.")
        if not info["paging_complete"]:
            print("Partial coverage. Selector and structured offer counts differ.")
        for row in data["results"]:
            if "path" in row:
                print(f"{row['title']} • NZD {row['card_price_nzd']} • {row['stock_label']} • {row['path']}")
            else:
                option = row["option"] or "option unknown"
                print(f"{row['title']} • {option} • {row['sku']} • NZD {row['price_nzd']} • {row['availability']}")
        print(f"{info['source_url']} retrieved {info['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
