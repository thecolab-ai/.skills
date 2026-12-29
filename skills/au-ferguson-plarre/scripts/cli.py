#!/usr/bin/env python3
"""Read one Ferguson Plarre Bakehouses online category in Victoria."""
import argparse
import unicodedata
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.fergusonplarre.com.au"
BASE = "https://" + HOST
OWNER = "Ferguson Plarre Bakehouses"
RIGHTS = "Personal, non-commercial use only. " + BASE + "/terms_and_conditions"
CATEGORIES = {
    "cakes": ("cakes-to-share", "Cakes to Share"),
    "cupcakes": ("cupcakes", "Cupcakes"),
    "lunch": ("lunch-pies-savouries", "Lunch Savouries"),
    "small": ("small-pies-savouries", "Small Savouries"),
    "family": ("family-savouries", "Family Savouries"),
}
NOTE = ("Undated category prices in AUD. Store prices may differ. No stock confirmation. "
        "A zero display means the price is unknown.")
HIDDEN = re.compile(r'<(?:s|strike|del|script|template|style)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)', re.I)
CARD = re.compile(r'<article\b[^>]*>.*?</article>', re.S)
PAGED = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?(?:next|prev)(?=[\s"'>/])""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=2000000, allowed_hosts={HOST})
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != HOST or target.query
            or target.path.removesuffix("/") != urlsplit(url).path.removesuffix("/")):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible_text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def product(card):
    title, = re.findall(r'<h3 class="c-card__title">(.*?)</h3>', card, re.S)
    name = visible_text(title)
    path, = set(re.findall(r'<a href="([^"]+)"', card))
    if (not name or not re.fullmatch(r"/[A-Za-z0-9-]+", path) or HIDDEN.search(card)
            or "\ufffd" in card or "c-card--product" not in card):
        raise ValueError("Invalid or hidden listing")
    labels = [visible_text(x) for x in re.findall(r'<span class="c-tag(?: [^"]*)?">(.*?)</span>', card, re.S)]
    price, = re.findall(r'<span class="u-tc--brand-red"><b>((?:from )?\$\d+\.\d{2})</b></span>', card)
    previous = re.findall(r'<span class="u-text-strikethrough"><b>(\$\d+\.\d{2})</b></span>', card)
    if len(previous) > 1 or ("Sale" in labels and not previous) or not all(labels):
        raise ValueError("Unverified sale")
    minimum = re.search(r'<span>(min\. [1-9]\d*)</span>', card)
    servings = re.search(r'class="c-card__servings-icon">.*?</span>\s*([1-9]\d*(?: / [1-9]\d*)*)</span>', card, re.S)
    minimum = minimum[1] if minimum else None
    servings = servings[1] if servings else None
    # Account for every visible word, including any new price qualifiers.
    expected = [*labels, name, *previous, price, minimum, servings]
    if visible_text(card) != " ".join(x for x in expected if x):
        raise ValueError("Unverified details")
    return dict(name=name, url=BASE + path, price=None if price.endswith("$0.00") else price,
                crossed_out=previous[0] if previous else None, minimum=minimum, servings=servings, labels=labels)


def parse(page, url, category):
    page = visible_html(page, retain_hidden=r'<article\b')
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page or f'<link href="{url}" rel="canonical">' not in page
            or f"<h1>{category}</h1>" not in page or PAGED.search(page)):
        raise ValueError("Missing, changed or paged category")
    section, = re.findall(r'(<section class="o-layout__block o-layout__list"[^>]*>.*?)</section>', page, re.S)
    (start, end, total), = re.findall(r"<p>\s*(\d+) - (\d+) of (\d+) for " + re.escape(category) + r"\s*</p>", section)
    cards = CARD.findall(section)
    outside = CARD.sub("", section)
    if not cards and re.search(r"maintenance|unavailable|unable to load|\ufffd", page, re.I):
        raise ValueError("Category could not be loaded")
    if (int(start) != int(bool(cards)) or end != total or len(cards) != int(total) or HIDDEN.search(outside)
            or section.count("<article") != len(cards) or section.count("</article>") != len(cards)
            or "c-card--product" in outside):
        raise ValueError("Hidden, incomplete or multi-page listing")
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            rows.append(product(card))
        except ValueError:
            title = re.search(r"<h3\b[^>]*>(.*?)</h3>", card, re.S)
            skipped.append(f"Item {pos} ({visible_text(title[1])[:100] if title else 'unreadable'})")
    counts = Counter(r["url"] for r in rows)
    skipped.extend(r["name"] + " (duplicate link)" for r in rows if counts[r["url"]] > 1)
    return [r for r in rows if counts[r["url"]] == 1], skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=CATEGORIES)
    parser.add_argument("--find", help="case-insensitive part of the listed name")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/cakes-to-share"
    try:
        args = parser.parse_args(argv)
        path, category = CATEGORIES[args.category]
        url = BASE + "/" + path
        term = plain(args.find)
        if args.find is not None and not term:
            raise Invalid("Enter a product name")
        page = fetch(url)
        rows, skipped = parse(page, url, category)
        results = [r for r in rows if term in plain(r["name"])]
        meta = provenance(url, OWNER, licence=RIGHTS)
        meta.update(category=category, currency="AUD", note=NOTE, total=len(rows)+len(skipped),
                    returned=len(results), partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    paging_complete=True)
        if not meta["total"]:
            meta["note"] += " No products listed. Availability unknown."
        elif not results:
            if skipped:
                return error_envelope(6, "No verified match in incomplete category", meta)
            return error_envelope(2, "No matching item in " + category, meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify bakery listing: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "on one page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            parts = [r["name"], r["price"] or "price unknown", *r["labels"]]
            if r["crossed_out"]:
                parts.append("was " + r["crossed_out"])
            if r["minimum"]:
                parts.append(r["minimum"])
            if r["servings"]:
                parts.append("servings " + r["servings"])
            print(*parts, r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
