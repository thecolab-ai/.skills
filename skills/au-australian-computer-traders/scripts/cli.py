#!/usr/bin/env python3
"""Browse Australian Computer Traders refurbished laptop prices, condition grades, configurations and SKUs by brand or budget category and page. Personal use only. No live stock or checkout checks."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.australiancomputertraders.com.au/"
NOTE = ("Personal non-commercial use only. Undated category snapshot. AUD on Australian site. "
        "Price, order and totals can differ between pages. Stock, final price and listing freshness unknown.")
CATEGORIES = {name: "laptop-computers/" + name + "-laptops/"
              for name in ("acer", "asus", "dell", "hp", "lenovo", "microsoft")}
CATEGORIES.update(apple="laptop-computers/apple-macbooks/", under500="laptops-under-500/",
                  under1000="laptops-under-1000/")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request_key(url):
    parts = urlsplit(url)
    params = sorted(parse_qsl(parts.query, keep_blank_values=True))
    return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), params


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8")


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def category_name(value):
    key = plain(value)
    for category, path in CATEGORIES.items():
        if key == plain(path.rstrip("/").split("/")[-1]) or key == category:
            return category
    return re.sub(r"^(?:laptops )?under ?\$? ?(500|1000)$", r"under\1", key)


def visible(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def data_values(markup, attribute):
    """Read identity and currency attributes even on otherwise unusable cards."""
    pattern = rf"""\sdata-{attribute}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))"""
    return [double or single or bare for double, single, bare in re.findall(pattern, markup, re.I)]


def card(sku, markup):
    require("\ufffd" not in markup, "Unreadable product card")
    name = visible(one(r'data-name="([^"]+)"', markup))
    link = one(r'data-url="([^"]+)"', markup)
    grade = visible(one(r'<span class="badge text-uppercase"[^>]*>(.*?)</span>', markup))
    require(name and sku.strip() and link.startswith(ROOT) and re.fullmatch(r"[a-zA-Z0-9._~-]+/?", link[len(ROOT):])
            and f'href="{link}"' in markup and grade in ("Grade A", "Grade B"), "Unverified product card")
    price_html = one(r'<p class="price [^"]*"[^>]*>(.*?)</p>', markup)
    display = visible(price_html).replace(",", "")
    pair = re.fullmatch(r"(?:WAS \$(\d+\.\d\d) )?\$(\d+\.\d\d)", display)
    require(pair, "Unknown price layout")
    was, current = pair.groups()
    active = re.sub(r"<(s|strike|del)\b[^>]*>.*?</\1>", "", price_html, flags=re.I | re.S)
    require(visible(active).replace(",", "").endswith("$" + current), "Withdrawn price")
    prices = re.findall(r'data-price="([^"]+)"', markup)
    require(float(current) > 0 and prices and all(float(x) == float(current) for x in prices),
            "Inconsistent price")
    require(all(value == "AUD" for value in data_values(markup, "currency")), "Unexpected currency")
    specs = []
    for group in re.findall(r'<ul class="text-start tw-list-disc">(.*?)</ul>', markup, re.S):
        specs.extend(visible(item) for item in re.findall(r"<li\b[^>]*>(.*?)</li>", group, re.S))
    return dict(sku=sku, title=name, grade=grade, price=current, was=was, url=link,
                specifications=specs)


def parse(page, url, category, number):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    require("</html>" in page and "\ufffd" not in re.sub(r"<article\b.*?</article>", "", page, flags=re.S),
            "Incomplete response")
    canonical = one(r'<link rel="canonical" href="([^"]+)"', page)
    require(canonical.removesuffix("/") == url.split("?")[0].removesuffix("/"), "Different laptop category returned")
    if 'class="empty-cat ' in page:
        empty = one(r'<div class="empty-cat text-center p-3">\s*<br>\s*'
                    r"<p>It looks like we don't currently have any stock of <strong>([^<]+)</strong>\.</p>", page)
        label = CATEGORIES[category].strip("/").split("/")[-1].replace("-", " ").replace("under ", "under $")
        require(visible(empty).casefold() == label
                and not re.search(r"""rel\s*=\s*['"]?next\b|maintenance|unavailable|unable to load""", page, re.I)
                and not any(marker in page for marker in (
            "<article", "pgnum=",
            "data-cart-sku=", "Product thumbnail", "Products&nbsp;Found", "Product&nbsp;Found", "Page navigation")),
            "Ambiguous empty category")
        if number > 1:
            raise InputError("No listings on requested page. Category stock unknown.")
        return [], dict(latest_data=None, category=category, page=number, currency="AUD", total=0,
                        returned=0, partial=False, skipped_count=0, skipped=[], next_page=None, paging_finished=True,
                        note="No listings in this category. Stock unknown. " + NOTE)
    total = int(one(r"<strong>(\d+)</strong>\s*Products?&nbsp;Found", page))
    offset = (number - 1) * 24
    require(total > 0, "Unverified zero product count")
    if offset >= total:
        raise InputError("No products on requested page")
    more = offset + 24 < total
    if total > 24:
        nav = one(r'<nav aria-label="Page navigation">(.*?)</nav>', page)
        require(one(r'aria-label="Current page">(\d+)</a>', nav) == str(number),
                "Requested page not confirmed")
        forward = re.findall(r'<a [^>]*aria-label="Go forward one page"[^>]*>', nav)
        require(len(forward) == int(more) and (not more or
                f'href="/{CATEGORIES[category]}?pgnum={number+1}"' in forward[0]), "Unexpected next page")
    else:
        require('aria-label="Current page"' not in page and 'aria-label="Go forward one page"' not in page,
                "Unexpected paging")
    cards = re.findall(r'<article\b(.*?)</article>', page, re.S)
    require(len(cards) == min(total-offset, 24) == page.count('<article') == page.count('</article>'),
            "Incomplete product list")
    parsed, skipped, rows = [], [], []
    skus, urls = Counter(), Counter()
    for position, markup in enumerate(cards, 1):
        header = markup.partition(">")[0]
        identifiers = data_values(header, "cart-sku")
        sku = identifiers[0] if len(identifiers) == 1 else None
        # Even a failed price or grade check can leave a conflicting identity.
        skus.update(set(identifiers))
        urls.update(set(data_values(markup, "url")))
        try:
            require(sku and 'aria-label="Product thumbnail"' in header, "Missing product identification")
            parsed.append((position, card(sku, markup)))
        except ValueError as exc:
            title = re.search(r'data-name="([^"]+)"', markup)
            skipped.append(dict(row=position, sku=sku,
                                title=visible(title[1]) if title else None, reason=str(exc)))
    for position, row in parsed:
        if skus[row["sku"]] > 1 or urls[row["url"]] > 1:
            skipped.append(dict(row=position, sku=row["sku"], title=row["title"], reason="Duplicate listing"))
        else:
            rows.append(row)
    require(rows, "No verifiable product cards")
    return rows, dict(latest_data=None, category=category, page=number, currency="AUD", total=total,
                      returned=len(rows), next_page=number+1 if more else None, paging_finished=not more,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=sorted(CATEGORIES), type=category_name)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Australian Computer Traders", licence="Australian Computer Traders. Personal non-commercial use only.")

    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 999:
            raise InputError("Use a page number from 1 to 999")
        url += CATEGORIES[args.category]
        if args.page > 1:
            url += f"?pgnum={args.page}"
        page = fetch_text(url, allowed_hosts={"www.australiancomputertraders.com.au"}, timeout=14, max_bytes=2_000_000)
        rows, info = parse(page, url, args.category, args.page)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Laptop listing not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Laptop listing: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(f"Page {meta['page']} | {len(rows)} of {meta['total']} | next {meta['next_page'] or 'none'}")
        if meta["partial"]:
            print("Partial listing. Skipped", meta["skipped_count"], meta["skipped"])
        for r in rows:
            print(r["sku"], r["grade"], "AUD", r["price"], "was " + r["was"] if r["was"] else "",
                  r["title"], r["url"], sep=" | ")
            if r["specifications"]:
                print("  ", " | ".join(r["specifications"]))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
