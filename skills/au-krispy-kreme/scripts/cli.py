#!/usr/bin/env python3
"""Read Australian Krispy Kreme online menu prices before postcode selection."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.krispykreme.com.au"
URL = "https://" + HOST + "/products"
OWNER = "Krispy Kreme Australia"
NOTE = ("Menu date unknown. Online prices before postcode selection. "
        "From is a starting price. No store availability or delivery confirmation.")
TERMS = "Personal viewing only. https://www.krispykreme.com.au/terms-and-conditions"
# rel can contain several space-separated link types.
NEXT_LINK = re.compile(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'>])""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = text.replace("®", "").replace("™", "").replace("&", " and ")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    return " ".join(html.unescape(value).split())


def single(pattern, text):
    value, = re.findall(pattern, text, re.S)
    return value


def product(card, section):
    # Limit price matching to the product's own price box, before the order controls.
    box = card[:card.index('<div class="product-item-quickly-addto')]
    if re.search(r'<(?:s|strike|del|template)\b|<[^>]*\s(?:aria-)?hidden\b|display\s*:\s*none|'
                 r'visibility\s*:\s*hidden|line-through|\ufffd', box, re.I):
        raise ValueError("unverified price visibility")
    url, name = single(r'<a class="product-item-link"\s+href="([^"]+)">([^<]+)</a>', box)
    if not re.fullmatch(re.escape(URL) + "/[a-z0-9-]+", url) or not clean(name):
        raise ValueError("unexpected link or name")
    pid = single(r'data-product-id="([0-9]+)"', box)
    main = box.split('<div class="old-price-block', 1)[0]
    main = re.sub(
        r'<span class="old-price">\s*<span class="price-container price-final_price tax weee">\s*'
        r'<span class="price-label">Regular Price</span>\s*'
        rf'<span id="old-price-{pid}" data-price-amount="\d{{1,5}}(?:\.\d{{1,2}})?" '
        r'data-price-type="(?:oldPrice)?" class="price-wrapper\s*">\s*'
        r'<span class="price">\s*\$\d{1,5}\.\d\d\s*</span>\s*</span>\s*</span>\s*</span>', '', main)
    kind, ref, amount, role = single(
        r'<span id="(product-price|from)-(\d+)"\s+data-price-amount="(\d{1,5}(?:\.\d{1,2})?)"'
        r'\s+data-price-type="([^"]*)"\s+class="price-wrapper\s*">\s*<span class="price">', main)
    shown = single(r'<span class="price">\s*\$(\d{1,5}\.\d\d)\s*</span>', main)
    if (ref != pid or Decimal(amount) <= 0 or Decimal(shown) != Decimal(amount)
            or main.count('data-price-amount=') != 1 or main.count('class="price"') != 1):
        raise ValueError("ambiguous amount")
    if main.count("</strong>") != 1:
        raise ValueError("ambiguous item heading")
    visible = clean(re.sub("<[^>]+>", " ", main.split("</strong>", 1)[1]))
    label_text = visible.split("$", 1)[0].strip()
    labels = [label_text] if label_text else []
    if ((kind, role) == ("from", "") and labels == ["From"]) or (
            (kind, role) == ("product-price", "finalPrice") and labels in ([], ["Special Price"], ["From"])):
        qualifier = labels[0] if labels else None
    else:
        raise ValueError("unknown price qualifier")
    packs = re.findall(r'<span class="pricing-type-label">([^<]*)</span>', main)
    if packs not in ([], ["Dozen"], ["Pack"]) or main.count('class="pricing-type"') != len(packs):
        raise ValueError("unknown pack label")
    if visible != " ".join(labels + ["$" + shown] + packs):
        raise ValueError("unrecognised price text")
    # Match the menu's standalone label, not a mention in explanatory text.
    order_labels = [clean(s) for s in re.findall(r"<span>([^<]*)</span>", card[len(box):])]
    return dict(section=section, name=clean(name), url=url, price_aud=float(shown),
                qualifier=qualifier, pack_label=packs[0] if packs else None,
                order_label="Available on same day" if "Available on same day" in order_labels else None)


def records(page):
    page = visible_html(page, prices=True)
    page = re.sub(r'<(?:script|style)\b[^>]*>.*?</(?:script|style)>|<!--.*?-->', '', page, flags=re.S | re.I)
    if ('</html>' not in page or f'<link rel="canonical" href="{URL}"' not in page
            or 'Enter Postcode' not in page or NEXT_LINK.search(page) or re.search(r'class="pages-item-next', page, re.I)):
        raise ValueError("Wrong page, extra page or missing postcode prompt")
    if re.search(r"under maintenance|temporarily (?:offline|unavailable)|unable to load|service unavailable", page, re.I):
        raise ValueError("Menu unavailable")
    counts = [(clean(name), int(n)) for name, n in re.findall(
        r'<li class="item">\s*<a href="[^"]+">\s*([^<]+)<span class="count">\s*(\d{1,5})\s*<', page)]
    groups = re.findall(r'<h3>([^<]+)</h3>\s*<ol class="products list items product-items">(.*?)</ol>', page, re.S)
    sections = [section for section, _ in counts]
    total = sum(n for _, n in counts)
    if (not counts or page.count('class="products list items product-items"') != len(groups)
            or len(set(sections)) != len(counts) or sections != [clean(s) for s, _ in groups]
            or len(counts) != page.count('class="count"') or total != page.count('class="product-item-info"')):
        raise ValueError("Cannot verify section names or totals")
    items, skipped = [], []
    for (section, expected), (_, group) in zip(counts, groups):
        cards = re.findall(r'<li class="item product product-item">(.*?)</li>', group, re.S)
        if len(cards) != expected or (not expected and group.strip()):
            raise ValueError(f"Incomplete section {section}")
        for pos, card in enumerate(cards, 1):
            try:
                items.append(product(card, section))
            except ValueError:
                title = re.search(r'class="product-item-link"[^>]*>([^<]+)</a>', card)
                skipped.append(f"{section} item {pos} {clean(title[1]) if title else 'unknown'}")
    urls = Counter(item["url"] for item in items)
    rows = []
    for item in items:
        if urls[item["url"]] != 1:
            skipped.append(f"Duplicate {item['section']} / {item['name']}")
        else:
            rows.append(item)
    if total and not rows:
        raise ValueError("No verifiable menu prices")
    if any(n == 0 for _, n in counts) and re.search(
            r"maintenance|unable to load|unavailable|temporarily offline|service error", page, re.I):
        raise ValueError("Unverified empty menu")
    return rows, skipped, dict(counts)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=20, max_bytes=5000000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Part of the item name")
    parser.add_argument("--section", help="Exact menu section")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=TERMS)

    try:
        args = parser.parse_args(argv)
        if not (args.name or args.section) or any(v is not None and not plain(v) for v in (args.name, args.section)):
            raise Invalid("Supply non-blank --name or --section")
        page = fetch_text(URL)
        rows, skipped, sections = records(page)
        section = plain(args.section)
        if section and section not in [plain(s) for s in sections]:
            raise Invalid("Unknown section. Choose from " + ", ".join(sections))
        term = plain(args.name)
        selected = [r for r in rows if term in plain(r["name"])
                    and (not section or section == plain(r["section"]))]
        if term:
            selected.sort(key=lambda row: plain(row["name"]) != term)
        info = meta()
        info.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), menu_date=None, note=NOTE)
        empty = [name for name, count in sections.items() if not count]
        if empty:
            info["note"] += f" No items listed for {', '.join(empty)}. Availability unknown."
        if not selected and rows and section not in [plain(name) for name in empty]:
            return error_envelope(6 if skipped else 2, "No verified match in partial menu" if skipped
                                  else "No matching menu item", info)
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify Krispy Kreme menu: {exc}", meta())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], TERMS)
        print(m["note"])
        print(m["returned"], "of", m["total"], "listings. One page.")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["section"], r["name"], r["qualifier"] or "", f"AUD {r['price_aud']:.2f}",
                  r["pack_label"] or "", r["order_label"] or "", r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
