#!/usr/bin/env python3
"""Read displayed and checkout-only furniture offers by category."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.loungelovers.com.au/"
NOTE = ("Undated AUD listings for the named configurations. Checkout promotions are advertised only. "
        "Terms apply. No stock or eligibility check.")
MONEY = r"\$([1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{0,5})"
PAGE_SIZE = 18


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, sorted(parse_qsl(parts.query, keep_blank_values=True))


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def normalise(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def card(article):
    path, title = one(r'<a [^>]+product-card-light-title[^>]+href="/(products/[a-z0-9-]+)">'
                      r'([^<]+)</a>', article)
    name = plain(title)
    block = one(r'<div class="flex items-baseline gap-3">(.*?)</div>', article)
    text = plain(block)
    require(name and plain(article).count("$") == text.count("$"), "Price outside expected block")
    sale = re.fullmatch(r"Original price was " + MONEY + r"\. Current price is " + MONEY +
                        r"\. " + MONEY + " " + MONEY + r"( [^$]+)?", text)
    regular = re.fullmatch(MONEY + r"( [^$]+)?", text)
    checkout = re.fullmatch(MONEY + " NOW " + MONEY + " PRICE APPLIED AT CHECKOUT", text)
    previous = promo = offer = None
    if sale:
        previous, price, shown, crossed, offer = sale.groups()
        require(previous == crossed and price == shown, "Conflicting sale prices")
        # Only the confirmed comparison amount may be struck through.
        block = re.sub(r"<(span|del|s|strike)\b[^>]*>\s*\$" + re.escape(previous) + r"\s*</\1>",
                       "", block, count=1, flags=re.I)
    elif checkout:
        price, promo = checkout.groups()
        offer = text[text.index("NOW "):]
    elif regular:
        price, offer = regular.groups()
    else:
        raise ValueError("Changed price or offer format")
    require("CHECKOUT" not in text.upper() or checkout, "Ambiguous checkout offer")
    require(not re.search(r"<(?:del|s|strike)\b|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through",
                          block, re.I), "Hidden or removed price or offer")
    return dict(name=name, url=ROOT + path, displayed_aud=int(price.replace(",", "")),
                original_aud=int(previous.replace(",", "")) if previous else None,
                advertised_checkout_aud=int(promo.replace(",", "")) if promo else None,
                offer_label=offer.strip() if offer else None, listing=plain(article))


def parse(page, url, number):
    page = visible_html(page, prices=True, retain_hidden=r'<span\b')
    page = re.sub(r"<script\b.*?</script>|<style\b.*?</style>", "", page, flags=re.S)
    canonical = one(r'<link rel="canonical" href="([^"]+)"', page)
    require("</html>" in page and endpoint(canonical) == endpoint(url.split("?")[0]),
            "Truncated or redirected category")
    name = plain(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    first, last, total = map(int, one(r">Showing (\d+)-(\d+) of (\d+)<", page))
    articles = re.findall(r"<article\b.*?</article>", page, re.S)
    require(not (last == total and re.search(r"""\srel\s*=\s*['"]?(?:[\w-]+\s+)*next\b""", page, re.I)),
            "Unexpected next link on last page")
    if not total:
        require(name and first == last == 0 and not articles and not re.search(
            r"<article|product-card|/products/|unable to load|unavailable|maintenance|try again|"
            r"service error|server error|failed to load|[?&](?:amp;)?(?:page|offset|start)=", page, re.I),
            "Inconsistent empty category")
        if number != 1:
            raise InputError("Page outside results")
        return [], dict(category=name, first=0, last=0, total=0, returned=0, page=1,
                        paging_complete=True, next_page=None, partial=False, skipped=[], skipped_count=0,
                        note="None listed. Availability unknown. " + NOTE, latest_data=None)
    require(name and first == (number - 1) * PAGE_SIZE + 1 and
            first <= last == min(number * PAGE_SIZE, total) and
            len(articles) == page.count("<article") == last - first + 1,
            "Incomplete or wrong result page")
    links = set()
    category = endpoint(url)[:-1]
    last_page = (total + PAGE_SIZE - 1) // PAGE_SIZE
    for href in re.findall(r"""<a\b[^>]*?\shref\s*=\s*['"]([^'"]+)['"]""", page, re.I):
        href = html.unescape(href)
        if not re.search(r"[?&](?:page|offset|start)=", href):
            continue
        target = endpoint(urljoin(url, href))
        if target[:-1] != category:
            continue
        (key, value), = target[-1]
        require(key == "page" and value.isdecimal() and 1 <= int(value) <= last_page,
                "Unexpected page link")
        links.add(int(value))
    require((number + 1 in links) == (last < total) and (number == 1 or number - 1 in links),
            "Inconsistent page links")
    rows, skipped, seen = [], [], set()
    for pos, block in enumerate(articles, 1):
        try:
            row = card(block)
            if row["url"] in seen:
                raise ValueError("Repeated listing")
            seen.add(row["url"])
            rows.append(row)
        except ValueError as exc:
            titles = re.findall(r'<a [^>]+product-card-light-title[^>]*>([^<]+)</a>', block)
            label = " / " + plain(titles[0]) if len(titles) == 1 else ""
            skipped.append(f"Card {pos}{label} ({exc})")
    if not rows:
        raise ValueError("No readable product cards")
    return rows, dict(category=name, first=first, last=last, total=total, returned=len(rows), page=number,
                      paging_complete=last == total, next_page=number + 1 if last < total else None,
                      partial=len(rows) < total, skipped=skipped, skipped_count=len(skipped),
                      note=NOTE + (f" Partial page. Skipped {len(skipped)}: " + ", ".join(skipped) if skipped else ""), latest_data=None)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", help="Furniture category path from the site")
    parser.add_argument("--page", type=int, action="append", help="page number (default 1)")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Lounge Lovers", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        pages = set(args.page or [])
        raw = args.category.strip().removeprefix(ROOT)
        path, sep, query = raw.partition("?")
        if sep:
            if not re.fullmatch(r"page=[1-9][0-9]{0,2}", query):
                raise InputError("Only a page number is supported in a category URL")
            pages.add(int(query[5:]))
        if len(pages) > 1:
            raise InputError("Conflicting page numbers")
        number = pages.pop() if pages else 1
        path = path.removeprefix("/").removesuffix("/")
        if not re.fullmatch(r"[a-z0-9/-]+", path):
            path = normalise(path).replace(" ", "-")
        if not re.fullmatch(r"(?:[a-z0-9-]{1,60}/)?[a-z0-9-]{1,60}", path) or path.split("/")[0] in {
                "products", "cart", "login", "search", "account", "order-confirmation", "logout", "checkout", "admin"}:
            raise InputError("Supply a clean furniture category path")
        if not 1 <= number <= 999:
            raise InputError("Page must be between 1 and 999")
        url += path + (f"?page={number}" if number > 1 else "")
        page = fetch_text(url, allowed_hosts={"www.loungelovers.com.au"}, timeout=14, max_bytes=3_000_000)
        rows, info = parse(page, url, number)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Category not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Lounge Lovers category: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(f"{meta['category']} {meta['first']}-{meta['last']} of {meta['total']}",
              "Next page " + str(meta["next_page"]) if meta["next_page"] else "Last page")
        for row in rows:
            print(re.sub(r"(Current price is [^ ]+\.) \$[\d,]+ \$[\d,]+", r"\1", row["listing"]),
                  row["url"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
