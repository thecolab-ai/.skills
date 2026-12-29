#!/usr/bin/env python3
"""Read Epson Australia's home projector model cards."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.epson.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/products/projectors-for-home/"
RIGHTS = "© Epson Australia Pty Ltd. Personal, non-commercial use only."
NOTE = ("AUD including GST. Page and price dates unknown. Unstated fields are unknown. "
        "Stock labels refer to Epson. Retailer mentions do not verify retailer inventory.")
SLIDE = '<li class="splide__slide">'
PAGED = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?(?:next|prev)(?=[\s"'>/])""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Normalise copied IDs while preserving distinct hyphenated identifiers."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[-\u2010-\u2015\u2212]", "-", text).casefold().strip()
    return re.sub(r"\s*-\s*|\s+", "-", text)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != HOST or target.query
            or target.path.removesuffix("/") != urlsplit(url).path.removesuffix("/")):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def product(card):
    (code, model), = re.findall(r"data-globalcode='([A-Za-z0-9_-]+)' data-productid='([A-Za-z0-9_-]+)'", card)
    (link, name), = re.findall(r'<div class="product-name">\s*<a href="([^"]+)"[^>]*>\s*<h3>(.*?)</h3>', card, re.S)
    name = clean(name)
    require(name and link == "/finder.asp?id=" + model, "Mismatched product link")
    highlights, = re.findall(r'<div class="product-highlights">\s*<ul>(.*?)</ul>', card, re.S)
    features = [clean(x) for x in re.findall(r"<li>(.*?)</li>", highlights, re.S)]
    require(features and all(features) and len(features) == highlights.count("<li"), "Changed highlights")
    pricing, = re.findall(r'<div class="product-pricing">(.*?)<div class="product-ctas\b', card, re.S)
    message, = re.findall(r'<div class="products-grid__message">(.*?)</div>', pricing, re.S)
    message = clean(message)
    stocks = re.findall(r'<span class="(in-stock|out-of-stock)">(.*?)</span>', pricing, re.S)
    stock = None
    if stocks:
        (kind, label), = stocks
        stock = clean(label)
        require(stock == {"in-stock": "In stock", "out-of-stock": "Out of stock"}[kind], "Stock mismatch")
    price = None
    require(not re.search(r"<(?:del|s|strike)\b|line-through", pricing, re.I), "Crossed-out price")
    amounts = re.findall(r'<div class="product-price">(.*?)</div>', pricing, re.S)
    if amounts:
        amount, = amounts
        match = re.fullmatch(r"\$(\d{1,3}(?:,\d{3})*|\d+)\.\d\d inc\. GST", clean(amount))
        require(match, "Unknown price or GST")
        price = match[0].split()[0][1:].replace(",", "")
    known = " ".join(x for x in [message, stock, clean(amounts[0]) if amounts else ""] if x)
    require(known == clean(pricing) and "\ufffd" not in clean(card), "Unrecognised pricing or damaged text")
    return dict(model=model, product_code=code, name=name, features=features, stock=stock,
                price_aud=price, message=message or None, url=BASE + link)


def card_name(card):
    title = re.search(r"<h3>(.*?)</h3>", card, re.S)
    if title and clean(title[1]):
        return clean(title[1])[:120]
    model = re.search(r"data-productid='([A-Za-z0-9_-]+)'", card)
    return model[1] if model else "unreadable"


def parse(page):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(f'rel="canonical" href="{URL}"' in page and "</html>" in page and
            not PAGED.search(page), "Incomplete or wrong catalogue")
    require(page.count(SLIDE) >= page.count('class="product-container"'),
            "Unexpected catalogue layout")
    grouped, skipped, empty = {}, {}, []
    pos = 0
    # The visible heading is outside the section and can be missing.
    for section in re.split(r"<section\b", page)[1:]:
        attrs, _, body = section.partition(">")
        content, end, _ = body.partition("</section>")
        cards = content.split(SLIDE)[1:]
        labels = re.findall(r'\baria-label="([^"]+)"', attrs)
        heading = clean(labels[0]) if len(labels) == 1 else None
        if not cards:
            if 'class="splide"' in attrs:
                require(end and heading and "\ufffd" not in heading and
                        re.fullmatch(r'\s*(<div class="splide__track">\s*)?'
                                     r'<ul(?: class="splide__list")?>\s*</ul>\s*(?(1)</div>\s*)', content),
                        "Unverified empty projector category")
                empty.append(heading)
            continue
        if not end or not heading or "\ufffd" in heading:
            for card in cards:
                pos += 1
                skipped[pos] = card_name(card)
            continue
        for card in cards:
            pos += 1
            try:
                require(card.count('class="product-container"') == 1, "Missing product")
                row = product(card)
            except ValueError:
                skipped[pos] = card_name(card)
                continue
            grouped.setdefault(row["model"], []).append((pos, heading, row))
    require(pos == page.count(SLIDE), "Missing product group")
    rows = []
    for entries in grouped.values():
        first = entries[0][2]
        if any(other != first for _, _, other in entries):
            skipped.update((i, row["name"]) for i, _, row in entries)
            continue
        rows.append(dict(first, categories=[title for _, title, _ in entries]))
    require(rows or (empty and not pos and not re.search(
        r"maintenance|unavailable|unable to load|data-productid|product-name|\ufffd", page, re.I)),
        "No verified projector cards")
    return rows, skipped, pos, empty


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", nargs="?", help="Exact model ID or product code, including bundle suffix")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Epson Australia", licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        model = plain(args.model)
        if args.model is not None and not re.fullmatch(r"[a-z0-9_-]+", model):
            raise Invalid("Supply an exact model ID or product code")
        page = fetch(URL)
        rows, skipped, count, empty = parse(page)
        selected = [r for r in rows if not model or model in (plain(r["model"]), plain(r["product_code"]))]
        meta.update(currency="AUD", note=NOTE, total=len(rows), returned=len(selected), total_cards=count,
                    paging_finished=True, partial=bool(skipped), skipped_count=len(skipped),
                    skipped_cards=sorted(skipped), skipped_names=[skipped[i] for i in sorted(skipped)])
        if model and not selected:
            if skipped or empty:
                meta["partial"] = True
                raise ValueError("No verifiable match in partial catalogue")
            raise Invalid("No matching home projector. Omit the model to list IDs.")
        if empty:
            meta["partial"] = True
            meta["note"] += f" No projectors listed for {', '.join(empty)}. Availability unknown."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify projector listing: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(m["source_url"], "retrieved", m["retrieved_at"], RIGHTS)
        print(m["returned"], "of", m["total"], "verified models from", m["total_cards"], "cards on one page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"])
            for position, name in zip(m["skipped_cards"], m["skipped_names"]):
                print(position, name)
        for r in doc["results"]:
            print(r["model"], r["product_code"], "|", r["name"], "| AUD", r["price_aud"] or "unknown",
                  "|", r["stock"] or "Stock unknown", r["message"] or "")
            print(", ".join(r["categories"]), r["url"])
            print(" | ".join(r["features"]))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
