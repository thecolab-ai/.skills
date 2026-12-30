#!/usr/bin/env python3
"""Read one Small Hire Gold Coast garden equipment category."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "smallhire.com.au"
ROOT = f"https://{HOST}/product-category/garden-care/"
CATEGORIES = ("boring-trenching", "chippers-stump-grinders", "clearing-cutting",
              "garden-tools", "lawn-care", "stihl-battery-range")
NOTE = ("Published hire rates in AUD. Price date unknown. POA means price on application. "
        "Rates may change. Extra fees may apply. Availability and final charges unknown.")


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


def category_slug(label):
    return "-".join(plain(label).replace("&", " ").split())


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    expected = parse_qs(requested.query, keep_blank_values=True, strict_parsing=True)
    actual = parse_qs(landed.query, keep_blank_values=True, strict_parsing=True)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or expected != actual):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def text(fragment):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", fragment)).split())


def require(value, message):
    if not value:
        raise ValueError(message)


def check_page(page, url):
    require("</html>" in page and f'rel="canonical" href="{url}"' in page,
            "Incomplete or unexpected category page")


def category_count(index, url):
    check_page(index, ROOT)
    require("\ufffd" not in index, "Unreadable category index")
    pattern = r'href="' + re.escape(url) + r'">\s*<mark class="count">(\d+) products?</mark>'
    totals = re.findall(pattern, index)
    require(len(totals) == 1, "Missing or ambiguous category count")
    return int(totals[0])


def equipment(page, url, total):
    check_page(page, url)
    require(total > 0, "Cannot verify an empty hire category")
    cards = page.split("<!-- .content-product -->")[:-1]
    require(cards and len(cards) <= total and page.count('class="product-title"') <= len(cards),
            "Cannot verify product list")
    more = bool(re.search(r"""<[^>]*\s(?:rel\s*=\s*['"]?next\b|class\s*=\s*['"][^'"]*\bpage-numbers\b)""",
                          page, re.I))
    rows, skipped, seen = [], [], set()
    for i, card in enumerate(cards, 1):
        title = re.findall(r'<h2 class="product-title">\s*<a href="([^"]+)">([^<]+)</a>\s*</h2>', card)
        if len(title) != 1 or not text(title[0][1]):
            skipped.append(f"card {i}")
            continue
        link, raw_name = title[0]
        name = text(raw_name)
        excerpt = re.findall(r'<div class="product-excerpt">(.*?)</div>', card, re.S)
        raw_rates = excerpt[0] if len(excerpt) == 1 else ""
        rates = text(raw_rates)
        if ("\ufffd" in name + rates + raw_rates
                or re.search(r"<(?:div|del|strike|s|template|script|style)\b|line-through|display\s*:\s*none|"
                             r"visibility\s*:\s*hidden|<[^>]*\shidden(?=[\s=/>])", raw_rates, re.I)
                or not re.fullmatch(r"https://smallhire\.com\.au/product/[a-z0-9-]+/", link)
                or link in seen or not re.search(r"\bPOA\b|\$\d+", rates)):
            skipped.append(name)
            continue
        seen.add(link)
        rows.append(dict(name=name, rates_text=rates, product_url=link))
    return rows, skipped, not more and len(cards) == total


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", type=category_slug, choices=CATEGORIES)
    parser.add_argument("--product", help="Part of the listed product name")
    parser.add_argument("--json", action="store_true")
    url, retry, code = ROOT, None, 0

    def metadata():
        return provenance(url, "Small Hire Gold Coast", licence="© Small Hire Gold Coast")

    try:
        args = parser.parse_args(argv)
        term = plain(args.product)
        if args.product is not None and not term:
            raise InputError("Supply a product name")
        category = ROOT + args.category + "/"
        total = category_count(fetch(ROOT), category)
        url = category + "?view_mode=list"
        items, skipped, finished = equipment(fetch(url), category, total)
        rows = [item for item in items if term in plain(item["name"])]
        meta = dict(metadata(), latest_data=None, category=args.category, count_source=ROOT,
                    total=total, returned=len(rows), omitted=total - len(items), skipped=skipped,
                    skipped_count=len(skipped),
                    complete=finished and not skipped, paging_finished=finished, currency="AUD", note=NOTE)
        if not items:
            doc = error_envelope(6, "No readable hire rates.", meta)
        elif not rows:
            message = ("No matching product in the category. Availability unknown." if meta["complete"]
                       else "Cannot confirm product matches in an incomplete listing.")
            doc = error_envelope(2 if meta["complete"] else 6, message, meta)
        else:
            doc = result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message = (4 if isinstance(exc, nzfetch.Blocked) else 5), f"network error: {exc}"
        retry = exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Cannot verify Small Hire rates: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    code = doc.get("error", {}).get("code", 0)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(doc["error"]["message"], url, file=sys.stderr)
        if doc["meta"].get("complete") is False:
            print("Partial listing. Omitted:", meta["omitted"], "Skipped:", meta["skipped_count"],
                  meta["skipped"], "Paging finished:", meta["paging_finished"], file=sys.stderr)
    else:
        print(url, meta["retrieved_at"], meta["note"])
        print(f"{len(rows)} of {total} items. Paging finished: {finished}.")
        if not meta["complete"]:
            print("Partial listing. Omitted:", meta["omitted"], "Skipped:", len(skipped), skipped)
        for row in rows:
            print(row["name"], "|", row["rates_text"])
            print(" ", row["product_url"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
