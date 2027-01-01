#!/usr/bin/env python3
"""Read the Gill Brothers Farm Produce homepage price table."""
import html, re, unicodedata
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
from urllib.parse import urlsplit
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "gillbrothers.co.nz"
SOURCE = "https://" + HOST + "/"
NOTE = ("Undated homepage table only. NZD for the listed offer. Check conflicting prices and "
        "unclear units with Gill Brothers. Online stock flags only, no shop or delivery guarantee.")
AMOUNT = r"(\d+\.\d{2})"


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def pricing(title, price, total):
    regular = re.fullmatch(r"\$ " + AMOUNT + r"(?: (.+))?", price)
    sale = re.fullmatch(r"\$ " + AMOUNT + r" Original price was: \$\1\. \$ " + AMOUNT
                        + r" Current price is: \$\2\.(?: (.+))?", price)
    if regular and "Original price" not in price and "Current price" not in price:
        current, label = regular.groups()
        previous = None
    elif sale:
        previous, current, label = sale.groups()
    else:
        raise ValueError("Unrecognised price or sale format")
    if (label and "$" in label or Decimal(current) <= 0 or previous and Decimal(previous) <= Decimal(current)
            or not re.fullmatch(r"\$?" + AMOUNT, total)):
        raise ValueError("Invalid amounts")
    amounts = re.findall(r"\$\s*(\d+(?:\.\d+)?)", title)
    issues = []
    if any(Decimal(value) != Decimal(current) for value in amounts):
        issues.append("Title and price disagree")
    if total != "$" + current:
        issues.append("Total and price disagree")
    verified = not issues
    unit = label
    if not label or not re.fullmatch(r"(?:per )?(?:kg(?: /kg)?|bag|bunch|pack|punnet)|each|\d+g", label, re.I):
        unit = None
        issues.append("Missing or unclear unit")
    elif re.search(r"\b\d+(?:\.\d+)?\s*(?:kg|g)\b", title, re.I) and "kg" in label.lower():
        unit = None
        issues.append("Title gives a weight but price is per kg")
    return dict(price_nzd=current if verified else None, previous_nzd=previous,
                price_text=price, total_text=total, unit=unit, issues=issues)


def parse(page):
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paged homepage")
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S)
    (start, count, total, number, pages), = re.findall(
        r"Showing ([01]) - (\d+) out of (\d+) Page (\d+) out of (\d+)", clean(page))
    if count != total or (start, number, pages) != ("0" if total == "0" else "1", "1", "1"):
        raise ValueError("Product table pagination changed")
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    headings = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if headings != ["Thumbnails", "Products", "Price", "Total Price", "Action"]:
        raise ValueError("Product columns changed")
    products = re.findall(r"<tr\b([^>]*)>(.*?)</tr>", table, re.S)[1:]
    if (len(products) != int(total) or table.count("</tr>") != len(products) + 1
            or len(re.findall(r"<tr\b", table)) != len(products) + 1):
        raise ValueError("Incomplete product table")
    if total == "0":
        if (not re.search(r"<tbody>\s*</tbody>", table)
                or re.search(r"/product/|data-href=|[?&]page=|unavailable|unable to load|failed to load|maintenance", page, re.I)):
            raise ValueError("Conflicting empty product table")
        return [], []
    rows, skipped = [], []
    urls = Counter(url for attrs, _ in products for url in re.findall(r'data-href="([^"]+)"', attrs))
    for pos, (attrs, body) in enumerate(products, 1):
        name = None
        try:
            title, = re.findall(r'data-title="([^"]+)"', attrs)
            name = html.unescape(title).strip()
            url, = re.findall(r'data-href="([^"]+)"', attrs)
            stock, = re.findall(r"\bstock_status_(\w+)", attrs)
            cells = re.findall(r"<td\b.*?</td>", body, re.S)
            if "\ufffd" in attrs or "\ufffd" in body:
                raise ValueError("Unreadable listing text")
            if (len(cells) != 5 or "wpt_price " not in cells[2] or "wpt_total " not in cells[3]
                    or 'data-quantity="1"' not in attrs or "product_type_simple" not in attrs
                    or stock not in ("instock", "outofstock") or not name or urls[url] != 1
                    or not re.fullmatch(r"https://gillbrothers\.co\.nz/product/[a-z0-9-]+/", url)):
                raise ValueError("Unverified product, stock flag or price columns")
            (href, visible), = re.findall(
                r"""<a\b[^>]*?\shref\s*=\s*['"]([^'"]+)['"][^>]*>(.*?)</a>""", cells[1], re.S)
            if href != url or clean(visible) != name:
                raise ValueError("Product link or title disagrees with listing")
            descriptions = re.findall(r"""<div class=['"]product_description['"]>(.*?)</div>""", cells[1], re.S)
            if len(descriptions) > 1:
                raise ValueError("Ambiguous product description")
            description = clean(descriptions[0]) if descriptions else None
            rows.append(dict(name=name, description=description, url=url, in_stock=stock == "instock",
                             **pricing(name, clean(cells[2]), clean(cells[3]))))
        except ValueError as exc:
            skipped.append(f"listing #{pos} ({name or 'unknown'}): {exc}")
    if not rows:
        raise ValueError(f"No verifiable listings. Skipped {len(skipped)}: {skipped}")
    return rows, skipped


def fetch_text(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested URL or filters")
    return body.decode("utf-8")


def fetch():
    return parse(fetch_text(SOURCE, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("search", nargs="?", help="part of product title or description")
    parser.add_argument("--stock", choices=("in", "out"))
    parser.add_argument("--sale", action="store_true", help="only marked-down listings")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, "Gill Brothers Farm Produce")

    try:
        args = parser.parse_args(argv)
        term = plain((args.search or "").strip())
        if args.search is not None and not term:
            raise InputError("Supply a non-empty product name")
        items, skipped = fetch()
        rows = [r for r in items if (term in plain(r["name"]) or term in plain(r["description"]))
                and (not args.stock or r["in_stock"] == (args.stock == "in"))
                and (not args.sale or r["previous_nzd"] is not None)]
        if items and not rows:
            if skipped:
                raise ValueError(f"Cannot confirm matches. Skipped {len(skipped)}: {skipped}")
            raise InputError("No matching homepage listing")
        return result_envelope(rows, dict(meta(), total=len(rows), listed=len(items) + len(skipped),
                                          paging_complete=not skipped, partial=bool(skipped),
                                          skipped_count=len(skipped), skipped=skipped,
                                          latest_data=None, currency="NZD",
                                          note=NOTE if items else "No products listed. Stock unknown. " + NOTE))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Gill Brothers listings: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = data["meta"]
        print("Gill Brothers Farm Produce", info["total"], "of", info["listed"], "listings")
        print(info["note"])
        if info["partial"]:
            print("Partial, skipped", info["skipped_count"], ", ".join(info["skipped"]))
        for row in data["results"]:
            print(row["name"], "in stock" if row["in_stock"] else "out of stock",
                  "NZD " + (row["price_nzd"] or "unknown"), row["unit"] or "unit unknown", sep=" | ")
            if row["description"] and row["description"] != row["name"]:
                print("  Description", row["description"])
            print("  Listed", row["price_text"], "| Total", row["total_text"], "|", row["url"])
            if row["issues"]:
                print("  Check", ", ".join(row["issues"]))
        print(SOURCE, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
