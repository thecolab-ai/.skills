#!/usr/bin/env python3
"""Read one Victa Australia push mower results page or mower specification sheet."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.victa.com.au"
ROOT = f"https://{HOST}"
PATH = "/products/lawn-mowers"
BASE = ROOT + PATH
NOTE = "Undated AUD listings. Specifications can change. No stock, dealer, warranty or freight check."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    require("<" not in value and "\ufffd" not in value and value.strip(), "Missing or changed text")
    return " ".join(html.unescape(value).split())


def price(value):
    require(re.fullmatch(r"\$(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]{2}", value), "Unverified dollar price")
    return value[1:].replace(",", "")


def listing(page, n):
    require(f'<link rel="canonical" href="{BASE}">' in page, "Wrong category")
    a, b, total = map(int, single(r'Displaying result (\d+) to (\d+) of (\d+)', page))
    grid, nav = single(r'<div class="products__grid grid [^"]*">(.*?)<div class="pagination">\s*<ul>(.*?)</ul>', page)
    numbers = re.findall(r'<a href="' + PATH + r'\?page=(\d+)" data-turbo-frame="_top">(\d+)</a>', nav)
    require(numbers and all(x == y == str(i) for i, (x, y) in enumerate(numbers, 1)), "Changed pagination")
    current = single(r'<li class="active"><a href="' + PATH + r'\?page=(\d+)"', nav)
    if n > len(numbers) == int(current) and b == total:
        raise Invalid("Page beyond the last Victa catalogue page")
    require(int(current) == n <= len(numbers) and 1 <= a <= b <= total, "Wrong results page")
    size = b if n == 1 else (a - 1) // (n - 1)
    require(size and a == (n - 1) * size + 1 and b == min(n * size, total)
            and (total + size - 1) // size == len(numbers), "Inconsistent total or range")
    next_page = n + 1 if b < total else None
    require(re.findall(r'href="([^"]+)" rel="next"', nav) ==
            ([f"{PATH}?page={next_page}"] if next_page else []), "Missing or changed next link")
    require(bool(empty_page.next_page(page, current=n)) == bool(next_page), "Page links disagree with the total")
    cards = grid.split('<div class="tease tease--product">')[1:]
    require(len(cards) == b - a + 1, "Incomplete mower grid")
    links = Counter(re.findall(r'<div class="h5 tease__title">\s*<a href="([^"]+)"', grid))
    rows, skipped = [], []
    for pos, card in enumerate(cards, a):
        try:
            path, label = single(r'<div class="h5 tease__title">\s*<a href="([^"]+)" data-turbo-frame="_top">'
                                 r'\s*([^<]+)</a>\s*</div>', card)
            require(re.fullmatch(PATH + r"/[a-z0-9-]+", path) and links[path] == 1 and
                    card.lstrip().startswith(f'<a href="{path}" data-turbo-frame="_top">'), "Inconsistent link")
            amount = price(single(r'<div class="tease__price">\s*([^<]*?)\s*</div>', card))
            rows.append(dict(title=text(label), slug=path.split("/")[-1], url=ROOT + path, price_aud=amount))
        except ValueError:
            skipped.append(pos)
    require(rows, "No verified mower listings")
    return rows, dict(page=n, total=total, first=a, last=b, next_page=next_page, paging_complete=b == total,
                      skipped_positions=skipped, partial=bool(skipped), skipped_count=len(skipped))


def single(pattern, source):
    matches = re.findall(pattern, source, re.S)
    require(len(matches) == 1, "Missing or ambiguous source field")
    return matches[0]


def specs(page):
    heading = r'<h3 class="specifications__title h6">([^<]+)</h3>\s*<div class="specifications__table">'
    groups = re.split(heading, page)
    require(len(groups) > 1 and len(groups) // 2 == page.count('class="specifications__table"')
            == page.count('class="specifications__title h6"'), "Missing specification groups")
    rows, skipped = [], []
    for label, block in zip(groups[1::2], groups[2::2]):
        section = text(label)
        if section == "Warranty Information":
            continue
        parts = re.split(r'(?=<div class="specifications__table__row")', block)
        require(not parts[0].strip() and len(parts) > 1 and
                len(parts) - 1 == block.count("specifications__table__row"), "Changed specification table")
        for pos, part in enumerate(parts[1:], 1):
            try:
                match = re.match(r'<div class="specifications__table__row">\s*'
                                 r'<div class="specifications__table__cel">([^<]+)</div>\s*'
                                 r'<div class="specifications__table__cel">([^<]+)</div>\s*</div>', part)
                require(match and part.count("specifications__table__cel") == 2, "Unverified specification")
                rows.append(dict(section=section, label=text(match[1]), value=text(match[2])))
            except ValueError:
                skipped.append(dict(section=section, position=pos))
    require(rows, "No verified specifications")
    return rows, skipped


def mower(page, slug):
    schemas = [empty_page.no_error(json.loads(data)) for data in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    products = [v for v in schemas if isinstance(v, dict) and v.get("@type") == "Product"]
    if not products and f'<link rel="canonical" href="{BASE}">' in page:
        listing(page, 1)
        raise Invalid("No matching mower. Use a listing slug")
    require(len(products) == 1, "Missing or ambiguous product")
    item = products[0]
    sku, category, name = single(r'<div class="eyebrow">\s*(\d+) - (Push Mowers|Utility Mower)\s*</div>\s*'
                                 r'<h1 class="h2">([^<]+)</h1>', page)
    path = (PATH if category == "Push Mowers" else "/products/utility-mower") + "/" + slug
    offer = item["offers"]
    require(single(r'<link rel="canonical" href="([^"]+)">', page) == ROOT + path
            and offer["url"] == path and item["sku"] == sku and text(name) == item["name"], "Different mower")
    amount = price(single(r'<div class="price ">\s*([^<]*?)\s*<div class="price__meta">\(inc\. GST\)</div>\s*</div>', page))
    require(offer["@type"] == "Offer" and offer["priceCurrency"] == "AUD"
            and re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", str(offer["price"]))
            and Decimal(str(offer["price"])) == Decimal(amount), "Price mismatch")
    rows, skipped = specs(page)
    return rows, dict(product=dict(title=text(name), model=sku, price_aud=amount, gst="inc. GST", url=ROOT + path),
                      total=len(rows) + len(skipped), paging_complete=True, partial=bool(skipped),
                      skipped_count=len(skipped), skipped_specs=skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--page", type=int, default=1)
    group.add_argument("--mower", help="Exact slug from a catalogue page")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.mower is not None:
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,180}", args.mower):
                raise Invalid("Supply the mower slug from a listing")
            url += "/" + args.mower
        elif not 1 <= args.page <= 999:
            raise Invalid("Use a page from 1 to 999")
        elif args.page > 1:
            url += f"?page={args.page}"
        # Victa redirects an unknown mower to the catalogue and a page past the end to the last page.
        # The checks below recognise both and report no match. Any other redirect is refused.
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=800000, timeout=15, expect_json=False)
        page = raw.decode("utf-8", "replace")
        require("</html>" in page, "Truncated Victa response")
        rows, info = mower(page, args.mower) if args.mower else listing(page, args.page)
        require(final == url, "Redirected to a different page")
        meta = provenance(url, "Victa Australia", licence="© Roy Gripske and Sons Pty Ltd")
        return result_envelope(rows, dict(meta, **info, returned=len(rows), latest_data=None, note=NOTE))
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 2 if exc.status == 404 and not exc.limited else 6 if isinstance(
            exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, "Victa Australia"), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Could not verify Victa data: {exc}"
    return error_envelope(code, message, provenance(url, "Victa Australia"))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print("Victa Australia", m["source_url"], m["retrieved_at"], NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m.get("skipped_specs", m.get("skipped_positions")))
        if "product" in m:
            p = m["product"]
            print(p["model"], p["title"], "AUD", p["price_aud"], p["gst"], p["url"])
            print(m["returned"], "of", m["total"], "specifications")
            for row in doc["results"]:
                print(row["section"], row["label"], row["value"], sep=" | ")
        else:
            print(m["first"], "to", m["last"], "of", m["total"], "Next page", m["next_page"] or "none")
            for row in doc["results"]:
                print(row["slug"], row["title"], "AUD " + row["price_aud"], row["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
