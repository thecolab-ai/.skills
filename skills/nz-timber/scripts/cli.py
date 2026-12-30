#!/usr/bin/env python3
"""Read advertised prices and labels from the NZ Timber shop page."""
import unicodedata
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "NZ Timber"
HOST = "www.nztimber.net.nz"
SITE = "https://" + HOST
URL = SITE + "/shop"
NOTE = ("Undated NZD card prices only. Keep the listed unit, pack or length with each price. "
        "Prices and stock require confirmation, especially for West Auckland. Check the shop "
        "for pickup restrictions. No confirmed availability, GST breakdown or delivery costs.")
CARD = re.compile(
    r'<div\s+class="product-list-item([^"]*)"\s+data-product-id="[^"]+"\s*>\s*'
    r'<a class="product-list-item-link" href=(/shop/p/[a-z0-9-]+) aria-label="([^"]+)">(.*?)</a>', re.S)
MONEY = r"\$([0-9]+\.[0-9]{2})"


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=4_000_000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or landed.query):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def key(value):
    value = plain(value).replace("×", "x")
    value = re.sub(r"(?<=\d)\s*(?:x|by)\s*(?=\d)", "x", value)
    value = re.sub(r"(?<=\d)\s+mm\b", "mm", value)
    # A title may say 07MM while the query ends in x07, x7 or x7mm.
    value = re.sub(r"(?<![\d.])0+(?=\d+(?:mm)?\b)", "", value)
    value = re.sub(r"\bnon\s*structural\b", "nonstructural", value)
    return value.replace("(", " ").replace(")", " ").split()


def matches(terms, title):
    words = " ".join(key(title))
    if "structural" in terms and "nonstructural" in words:
        return False
    for term in terms:
        # A part number or dimension must not cut through a larger number.
        if re.fullmatch(r"\d+x\d+mm", term):
            term = term[:-2]  # Board dimensions are usually labelled without a unit.
        pattern = re.escape(term)
        if term[0].isdigit():
            pattern = r"(?<![\d.])" + pattern
        if term[-1].isdigit():
            pattern += r"(?!\d|\.\d)"
        if not re.search(pattern, words):
            return False
    return True


def product(flags, path, label, card):
    (title, raw, mark), = re.findall(
        r'<div class="product-list-item-title">(.*?)</div>\s*'
        r'<div class="product-list-item-price">(.*?)</div>\s*</div>\s*'
        r'<div class="product-list-item-status">(.*?)</section>', card, re.S)
    name, price, badge = clean(title), clean(raw), clean(mark)
    if re.search(r"<(?:s|strike|del)\b|line-through", raw.split("Original Price:")[0], re.I):
        raise ValueError("Withdrawn price.")
    if not name or name != clean(label) or flags.strip() not in ("", "on-sale", "sold-out", "sold-out on-sale"):
        raise ValueError("Unexpected product or flags.")
    expected = "Sold out" if "sold-out" in flags else "Sale" if "on-sale" in flags else ""
    if badge != expected:
        raise ValueError("Badge disagrees with product status.")
    sale = re.fullmatch("Sale Price: " + MONEY + " Original Price: " + MONEY, price)
    plain = re.fullmatch("(from )?" + MONEY, price)
    if sale and "on-sale" in flags:
        amount, original = sale.groups()
        if Decimal(amount) >= Decimal(original):
            raise ValueError("Sale and original prices disagree.")
        basis = "sale"
    elif plain and ("on-sale" not in flags or plain[1]):
        amount, original = plain[2], None
        basis = "from" if plain[1] else "listed"
    else:
        raise ValueError("Unknown price display.")
    if "contact for price" in name.casefold() and price == "$0.00":
        amount, basis = None, "contact"
    elif amount == "0.00" or original == "0.00" or "contact for price" in name.casefold():
        raise ValueError("Unverified zero or conflicting contact price.")
    return dict(title=name, url=SITE + path, price_nzd=amount, basis=basis, original_nzd=original,
                badge=badge or None, availability="marked sold out" if badge == "Sold out" else "unknown")


def parse(page):
    body = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in body or "NZ Timber</title>" not in body
            or 'id="footer-sections"' not in body or
            re.search(r'rel=["\x27]next|[?&](?:page|offset)=|pagination|load-more', body, re.I)
            or re.search(r">\s*load more\b", body, re.I)):
        raise ValueError("Incomplete, paged or unexpected shop.")
    # Bound a broken link or price cell to its own card.
    parts = re.split(r'(?=<div\s+(?:class="product-list-item[ "]|[^>]*\bdata-product-id=))', body)
    cards = parts[1:]
    if not cards:
        raise ValueError("Cannot verify an empty product grid.")
    if 'data-product-id=' in parts[0] or 'class="product-list-item-link"' in parts[0]:
        raise ValueError("Unrecognised product grid.")
    # Check every card link, including quoted paths on damaged cards.
    # The shop also links to products outside the listing grid.
    paths = Counter(re.findall(
        r"""<a\b(?=[^>]*\bproduct-list-item-link\b)[^>]*\shref\s*=\s*["']?(/shop/p/[a-z0-9-]+)(?=["'\s>])""",
        body))
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        label = re.search(r'class="product-list-item-title">(.*?)</div>', card, re.S)
        if not label:
            label = re.search(r'aria-label="([^"]+)"', card)
        try:
            match = CARD.match(card)
            if not match or "\ufffd" in html.unescape(match[0]) or any(
                    card.count(f'class="product-list-item-{k}"') != 1 for k in ("link", "title", "price", "status")):
                raise ValueError("Missing or unreadable card fields.")
            if paths[match[2]] != 1:
                raise ValueError("Repeated product link.")
            rows.append(product(*match.groups()))
        except ValueError as exc:
            skipped.append(dict(position=pos, title=clean(label[1]) if label else None, reason=str(exc)))
    return rows, skipped


def run(argv):
    meta = provenance(URL, OWNER, licence="No open reuse licence identified")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("query", help="words or dimensions in a product title, in any order")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        term = key(args.query)
        if not term:
            raise Invalid("Enter a product name or dimensions.")
        page = read_source(URL)
        rows, skipped = parse(page)
        selected = [r for r in rows if matches(term, r["title"])]
        meta.update(provenance(URL, OWNER), currency="NZD", note=NOTE, listed=len(rows) + len(skipped),
                    total=len(selected), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, scope="Visible shop cards only. No independent public product total.")
        if not selected:
            if skipped:
                raise ValueError("No verified match in partial shop.")
            raise Invalid("No matching NZ Timber card. Availability unknown.")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify NZ Timber shop: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
        return error["code"] if error else 0
    if out["meta"].get("partial"):
        print("Partial shop. Skipped", out["meta"]["skipped_count"], out["meta"]["skipped"])
    if error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print("{total} matches of {listed} cards. {scope}".format(**meta))
        print(meta["note"])
        for row in out["results"]:
            print(row["title"], row["badge"] or "", "availability", row["availability"])
            print(row["basis"], row["price_nzd"] or "for price",
                  "original " + row["original_nzd"] if row["original_nzd"] else "", row["url"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
