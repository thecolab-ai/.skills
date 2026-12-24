#!/usr/bin/env python3
"""Read The School Uniform Co. school directory and one school's online collection."""
import unicodedata
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

HOST = "www.schooluniform.co.nz"
BASE = "https://" + HOST
INDEX = BASE + "/pages/shop"
LIMIT = 100
OWNER = "The School Uniform Co."
OPTIONS = dict(allowed_hosts=[HOST], timeout=15, max_bytes=1_500_000)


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


def visible(page):
    if ('Shopify.currency = {"active":"NZD"' not in page or "</html>" not in page
            or OWNER not in page or "\ufffd" in page):
        raise ValueError("unverified storefront or currency")
    body = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    if re.search(r"[?&]page=\d|load more", body, re.I):
        raise ValueError("paged listing")
    empty_page.no_next_page(page)
    return body


def schools(page):
    body = visible(page)
    cards = re.findall(r'<div class="collection-grid-item">\s*<a href="(/collections/[a-z0-9-]+)">'
                       r'(?:(?!</a>).)*?<h3>([^<]+)</h3>\s*</a>', body, re.S)
    rows = [dict(school=html.unescape(label).strip(), url=BASE + path) for path, label in cards]
    if ("SHOP BY SCHOOL" not in body or len(rows) != 17 or len(rows) != body.count('class="collection-grid-item"')
            or any(not row["school"] for row in rows)
            or any(len({r[key].casefold() for r in rows}) != len(rows) for key in ("url", "school"))):
        raise ValueError("changed school directory")
    return rows


def handles(page, url):
    if f'<link rel="canonical" href="{url}"' not in page:
        raise ValueError("unexpected school collection")
    body = visible(page)
    found = set(re.findall(r'href="/products/([a-z0-9-]+)"', body))
    if not found and "MORE INFO" not in body and "/products/" not in body:
        # An app adds its scripts after the closing tag. They must stay invisible.
        store, _, extra = page.rpartition("</html>")
        if empty_page.visible(extra):
            raise ValueError("unexpected text after the collection page")
        empty_page.check(store + "</html>", notice="Sorry, there are no products in this collection")
        return found
    if not 0 < len(found) < LIMIT or len(found) != body.count("MORE INFO"):
        raise ValueError("incomplete or paged school collection")
    return found


def parse(data, expected):
    products = data["products"]
    if (set(data) != {"products"} or not isinstance(products, list) or len(products) != len(expected)
            or {p["handle"] for p in products} != expected):
        raise ValueError("displayed products and feed differ")
    ids, variants = set(), set()
    rows = []
    for product in products:
        pid, title = product["id"], product["title"].strip()
        options, choices = product["options"], product["variants"]
        names = [o["name"] for o in options]
        if (type(pid) is not int or pid <= 0 or pid in ids or not title or not 1 <= len(options) <= 3
                or len(set(names)) != len(names) or not all(n.strip() for n in names)
                or not isinstance(choices, list) or not 0 < len(choices) < 100):
            raise ValueError("unexpected item, options or variant count")
        ids.add(pid)
        for i, opt in enumerate(options, 1):
            values = [v[f"option{i}"] for v in choices]
            if (opt["position"] != i or not all(x.strip() for x in values)
                    or sorted(set(values)) != sorted(opt["values"])):
                raise ValueError("option coverage differs from listing")
        combinations = set()
        for v in choices:
            vid, price = v["id"], v["price"]
            stamp = v.get("updated_at") or None
            if stamp:
                updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if updated.utcoffset() is None or updated > datetime.now(timezone.utc):
                    raise ValueError("Invalid variant timestamp")
            labels = tuple(v[f"option{i}"] for i in range(1, len(options) + 1))
            if (type(vid) is not int or vid <= 0 or vid in variants or v["product_id"] != pid
                    or type(v["available"]) is not bool or labels in combinations
                    or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price) or price == "0.00"):
                raise ValueError("invalid variant, price, time or availability")
            variants.add(vid)
            combinations.add(labels)
            rows.append(dict(title=title, options=dict(zip(names, labels)), price_nzd=price,
                             listed_available=v["available"], variant_updated_at=stamp,
                             url=BASE + "/products/" + product["handle"] + "?variant=" + str(vid)))
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("school", nargs="?", help="unique school name fragment, omit for directory")
    parser.add_argument("--item", help="item title substring")
    parser.add_argument("--size", help="exact size label")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, OWNER, licence="All rights reserved")

    try:
        args = parser.parse_args(argv)
        if any(s is not None and not plain(s) for s in (args.school, args.item)) or (args.size is not None and not args.size.strip()):
            raise InputError("Use non-empty search terms")
        if not args.school and (args.item or args.size):
            raise InputError("Name a school when filtering products")
        directory = schools(nzfetch.fetch_text(url, **OPTIONS, same_page=True))
        if not args.school:
            return result_envelope(directory, dict(meta(), total=len(directory), returned=len(directory),
                                   paging_complete=True, directory_date=None,
                                   note="Undated school list. Some collections may be empty."))
        selected = [r for r in directory if plain(args.school) in plain(r["school"])]
        if len(selected) != 1:
            raise InputError("Use a unique school name. Omit arguments for the directory.")
        school, = selected
        url = school["url"]
        expected = handles(nzfetch.fetch_text(url, **OPTIONS, same_page=True), url)
        feed = url + f"/products.json?limit={LIMIT}"
        rows = parse(nzfetch.fetch_json(feed, **OPTIONS, same_page=True), expected)
        matches = [r for r in rows if plain(args.item) in plain(r["title"])
                   and (not args.size or args.size.strip().casefold() == r["options"].get("Size", "").casefold())]
        if rows and not matches:
            raise InputError("No matching product or exact size label in this school collection")
        info = dict(meta(), school=school["school"], feed_url=feed, products=len(expected), total=len(rows),
                    returned=len(matches), paging_complete=True, price_date=None,
                    note="NZD including GST. Online listing flag only. Physical stock, delivery, school rules "
                         "and effective prices at checkout unknown. Update times can refresh on access.")
        if not rows:
            info["note"] += " The school collection lists no products."
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify school collection ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info.get("school", OWNER), info["returned"], "of", info["total"],
              "variants" if "school" in info else "schools")
        print(info["note"])
        for row in data["results"]:
            if "school" in row:
                print(row["school"], row["url"])
            else:
                print(row["title"], "•", ", ".join(f"{k} {v}" for k, v in row["options"].items()))
                print(" NZD", row["price_nzd"], "listed available", row["listed_available"],
                      "feed timestamp", row["variant_updated_at"] or "unknown")
                print(" ", row["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
