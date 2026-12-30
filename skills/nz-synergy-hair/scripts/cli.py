#!/usr/bin/env python3
"""Read a page of Synergy Hair NZ sale prices for temporary personal viewing."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.synergyhair.co.nz"
BASE = "https://" + HOST
SALE = "/collections/sale"
SIZE = 12
NOTE = ("Temporary personal, non-commercial viewing only. NZD listing prices. "
        "No stock guarantee, item update date or offer end date.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=20, max_bytes=3000000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or sorted(parse_qsl(landed.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


def one(pattern, text):
    hit, = re.findall(pattern, text, re.S)
    return hit.strip()


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def card(part):
    article = one(r'^\s*(<article\s+class="product-card"\s+data-sale="true"\s*>.*?</article>)', part)
    if (part.count("<article") != 1 or "\ufffd" in article
            or re.search(r'<(?:template|script|del|strike)\b|\shidden\b|class="[^"]*\bhidden\b|display\s*:\s*none|line-through',
                         article, re.I)):
        raise ValueError
    # The crossed-out regular price is the only expected strike in a sale card.
    if len(re.findall(r"<s\b", article, re.I)) != 1:
        raise ValueError
    link = one(r'<a class="product-card__name-link" href="(/products/[a-z0-9-]+)">', article)
    name = clean(one(r'<h3 class="product-card__name">(.*?)</h3>', article))
    if (not name or link != one(r'class="product-card__media-link"\s+href="([^"]+)"', article)
            or article.count("price__current") != 1):
        raise ValueError
    price = one(r'<div class="price price--card price--sale product-card__price"\s+data-price\s*>(.*?)</div>', article)
    sale = one(r'<span class="price__current">\$([0-9,]+\.[0-9]{2})</span>', price)
    regular = one(r'<s class="price__compare">\s*<span class="price__sr">Regular price</span>\s*\$([0-9,]+\.[0-9]{2})</s>', price)
    if (clean(price) != f"Sale price ${sale} Regular price ${regular}"
            or any(not re.fullmatch(r"(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*|0)\.\d{2}", v) for v in (sale, regular))):
        raise ValueError
    sale, regular = sale.replace(",", ""), regular.replace(",", "")
    if not 0 < Decimal(sale) < Decimal(regular):
        raise ValueError
    badges = re.findall(r'<div class="product-card__badges">(.*?)</div>', article, re.S)
    if len(badges) > 1 or ('sale-badge' in article and not badges):
        raise ValueError
    sold = re.findall(r'<span class="product-card__sold-out-label">([^<]+)</span>', article)
    if sold not in ([], ["Sold out"]) or ("data-sold-out" in article) != bool(sold):
        raise ValueError
    return dict(name=name, sale_nzd=sale, regular_nzd=regular, labels=clean(badges[0]) if badges else None,
                sold_out_label=sold[0] if sold else None, url=BASE + link)


def page_url(number):
    return BASE + SALE + (f"?page={number}" if number > 1 else "")


def parse(page, number):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or one(r'<link\s+rel="canonical"\s+href="([^"]+)"', page) != page_url(number)
            or json.loads(one(r"Shopify\.currency = (\{[^}]+\});", page))["active"] != "NZD"):
        raise ValueError("Unexpected country, page or currency")
    total = int(one(r'<p class="collection-header__count" data-header-count>(\d+) products?\s*</p>', page))
    if not total:
        visible = re.sub(r"<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
        if visible.count("data-header-count") != 1:
            raise ValueError("Missing or repeated visible product count")
        # A separate Shopify section below the grid recommends unrelated items.
        collection = visible.split("data-header-count", 1)[1].split('<div id="shopify-section-', 1)[0]
        if (number != 1 or re.search(r"unavailable|unable to load|under maintenance", clean(visible), re.I)
                or re.search(r"""rel\s*=\s*['"]?(?:next|prev)\b|product-grid__item""", visible, re.I)
                or re.search(r"<article\b[^>]*product-card", collection, re.I)):
            raise ValueError("Inconsistent empty collection")
        if "data-grid-list" in visible:
            grid = one(r'<ul\s+class="product-grid__list"\s+data-grid-list[^>]*>(.*?)</ul>', visible)
            viewed = one(r'<p class="product-grid__count" data-count-text>(.*?)</p>', visible)
            if (grid or "data-empty" in visible or one(r'data-total="(\d+)"', visible) != "0"
                    or clean(viewed) != "You've viewed 0 of 0 products"):
                raise ValueError("Inconsistent empty grid counts")
        else:
            panel = one(r'<div class="product-grid__results" data-results>(.*?)</div>\s*</div>', visible)
            message = one(r'<p class="product-grid__empty-message">([^<]+)</p>', panel)
            if (not panel.startswith('<div class="product-grid__empty" data-empty>')
                    or message != "No products found" or "data-total=" in visible or "data-count-text" in visible):
                raise ValueError("Inconsistent empty collection")
        return [], dict(page=1, expected_on_page=0, total=0, returned=0, next_page=None,
                        paging_complete=True, partial=False, skipped=[], skipped_count=0, updated_at=None,
                        note="No sale products listed. Stock unknown. " + NOTE)
    grid = one(r'<ul\s+class="product-grid__list"\s+data-grid-list[^>]*>(.*?)</ul>', page)
    parts = grid.split('<li class="product-grid__item">')[1:]
    start = (number - 1) * SIZE
    if number > 1 and start >= total and not parts and "<article" not in grid:
        raise Invalid("No items listed on this page")
    viewed = min(total, start + SIZE)
    expected, more = viewed - start, viewed < total
    if (expected < 0 or len(parts) > expected or grid.count("<article") > expected
            or int(one(r'data-total="(\d+)"', page)) != total
            or clean(one(r'<p class="product-grid__count" data-count-text>(.*?)</p>', page))
            != f"You've viewed {viewed} of {total} products"
            or re.findall(r'<link rel="next" href="([^"]+)"', page) != ([SALE + f"?page={number+1}"] if more else [])
            or re.findall(r'<link rel="prev" href="([^"]+)"', page) != ([SALE + f"?page={number-1}"] if number > 1 else [])):
        raise ValueError("Inconsistent totals or page links")
    candidates, skipped = [], []
    for pos, part in enumerate(parts, 1):
        label = f"page {number} card {pos}"
        try:
            candidates.append((label, card(part)))
        except ValueError:
            skipped.append(label)
    skipped.extend(f"page {number} missing card {i+1}" for i in range(expected - len(parts)))
    counts = Counter(item["url"] for _, item in candidates)
    rows = []
    for label, item in candidates:
        if counts[item["url"]] > 1:
            skipped.append(label + " duplicate " + item["url"])
        else:
            rows.append(item)
    if not rows:
        raise ValueError("No verifiable listings")
    return rows, dict(page=number, expected_on_page=expected, total=total, returned=len(rows),
                      next_page=number + 1 if more else None, paging_complete=not more, partial=bool(skipped),
                      skipped=skipped, skipped_count=len(skipped), updated_at=None,
                      note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = page_url(1)

    def meta():
        return provenance(url, "Synergy Hair NZ", licence="© Synergy Hair Ltd. Personal temporary viewing only.")

    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 999:
            raise Invalid("Use page 1 to 999")
        url = page_url(args.page)
        page = read_source(url)
        rows, detail = parse(page, args.page)
        return result_envelope(rows, dict(meta(), **detail))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Could not verify Synergy Hair listings ({exc})", meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Page", m["page"], "•", m["returned"], "of", m["total"], "listings. Next page", m["next_page"] or "none")
        print(m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(" • ".join(x for x in (row["name"], "sale $" + row["sale_nzd"], "regular $" + row["regular_nzd"],
                                          row["labels"], row["sold_out_label"], row["url"]) if x))
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
