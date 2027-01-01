#!/usr/bin/env python3
"""Read NZ Laptops sale cards and individual computer listings."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.nzlaptops.co.nz"
BASE = "https://" + HOST + "/"
PRODUCT = BASE + "Product.aspx?ID="
DOLLARS = r"\$([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(expected.query, keep_blank_values=True))


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not same_request(url, final):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def field(page, key):
    values = re.findall(r'<div class="WS_' + key + r'">(.*?)</div>', page, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError(f"missing or repeated field {key}")
    return values[0].strip()


def listing(key, name, stock, price):
    count = re.fullmatch(r"Stock: ([0-9]+)", clean(stock))
    match = re.fullmatch(r"(?:<strike>" + DOLLARS + r"</strike>\s*)?" + DOLLARS, html.unescape(price))
    if not count or not match:
        raise ValueError("unrecognised price or stock count")
    return dict(product_id=key, title=clean(name), stock_units=int(count[1]), price_nzd=match[2].replace(",", ""),
                struck_nzd=match[1].replace(",", "") if match[1] else None, url=PRODUCT + key)


def card_body(fragment):
    # The split leaves the card's opening div implicit. Stop at its matching
    # close so a later link or price cannot fill a missing field.
    depth = 1
    for tag in re.finditer(r"</?div\b[^>]*>", fragment, re.I):
        depth += -1 if tag[0].startswith("</") else 1
        if not depth:
            return fragment[:tag.start()]
    raise ValueError("Unclosed sale card")


def sale(page, skipped=None):
    if skipped is None:
        skipped = []
    prefix, *items = page.split('<div class="WS_PLItem"')
    if (page.count("<h3>What's on Sale</h3>") != 1
            or 'href="/Product.aspx?ID=' in prefix
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("missing, incomplete or paged homepage sale")
    if not items:
        raise ValueError("Missing sale listings")
    rows = []
    seen = set()
    for pos, fragment in enumerate(items, 1):
        ids = []
        try:
            item = card_body(fragment)
            ids = re.findall(r'href="/Product\.aspx\?ID=([1-9][0-9]+)"', item)
            key, = ids
            if key in seen or item.count('href="/Product.aspx?ID=') != 1:
                raise ValueError("duplicate product or ambiguous link")
            rows.append(listing(key, *(field(item, f"PLItem_{n}") for n in (248, 249, 250))))
            seen.add(key)
        except ValueError:
            skipped.append(f"card {pos}" + (f" (ID {ids[0]})" if len(ids) == 1 else ""))
    if not rows:
        raise ValueError("No readable sale cards")
    return rows


def detail(page, key):
    if page.count(f'action="Product.aspx?ID={key}"') != 1:
        raise ValueError("wrong or missing product")
    row = listing(key, *(field(page, f"PVItem_{n}") for n in (501, 497, 493)))
    raw = field(page, "PVItem_503")
    if "<div" in raw:
        raise ValueError("changed listing description")
    lines = [text for value in re.split(r"<br\s*/?>", raw, flags=re.I) if (text := clean(value))]
    row.update(seller_text=lines, product_code=clean(field(page, "PVItem_504")))
    labels = {}
    for line in lines:
        label, separator, value = line.partition(":")
        if separator:
            labels.setdefault(plain(label), []).append(line if value.strip() else None)
    for name in ("condition", "warranty", "model", "operating_system", "in_the_box", "battery", "note"):
        matches = labels.get(name.replace("_", " "), [])
        row[name] = matches[0] if len(matches) == 1 else None
    return row


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    cards = sub.add_parser("sale", allow_abbrev=False)
    product = sub.add_parser("product", allow_abbrev=False)
    product.add_argument("product_id")
    for command in (cards, product):
        command.add_argument("--json", action="store_true")
    url = BASE

    def meta():
        return provenance(url, "NZ Laptops", licence="NZ Laptops site policies. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.command == "product":
            if not re.fullmatch("[1-9][0-9]{1,8}", args.product_id):
                raise InputError("Use the numeric product ID shown on a sale card")
            url = PRODUCT + args.product_id
        page = fetch_text(url, allowed_hosts=[HOST], timeout=12, max_bytes=1_000_000)
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
        if "</html>" not in page:
            raise ValueError("incomplete page")
        skipped = []
        if args.command == "sale":
            rows = sale(page, skipped)
            note = "Homepage sale only. See product pages for faults, grades and warranties."
        else:
            rows = [detail(page, args.product_id)]
            note = ("Seller text is unverified listing data. Check for faults and conflicting specifications. "
                    "Missing condition or warranty labels mean unknown.")
        if skipped:
            note += f" Skipped {len(skipped)} unreadable or duplicate cards: " + ", ".join(skipped) + "."
        info = dict(meta(), total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    skipped=skipped, skipped_count=len(skipped),
                    updated_at=None, note=note + " Undated. Stock may change.")
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify NZ Laptops listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "listings.", info["note"])
        for r in data["results"]:
            print(r["product_id"], r["title"], "• NZD", r["price_nzd"], "• Stock", r["stock_units"])
            if r["struck_nzd"]:
                print("  Crossed out NZD", r["struck_nzd"])
            print(" ", r["url"])
            if "seller_text" in r:
                print("  Product code", r["product_code"])
                print(" ", r["condition"] or "Condition unknown", "•", r["warranty"] or "Warranty unknown")
                print("  Seller text")
                for line in r["seller_text"]:
                    print("  >", line)
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
