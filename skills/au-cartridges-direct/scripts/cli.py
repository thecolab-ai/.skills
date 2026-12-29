#!/usr/bin/env python3
"""Read one CartridgesDirect Australia search page or product listing."""
import argparse
import html
import json
import re
import sys
import unicodedata
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "cartridgesdirect.com.au"
ROOT = "https://" + HOST + "/"
HANDLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{1,230}/?")
SEARCH_NOTE = "Keyword results include printers and accessories. No compatibility or update date."
NOTE = ("Price date unknown. Model mentions are literal text only. Description and Details can disagree. "
        "Compatibility, yield basis and stock unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or duplicate storefront field")
    return matches[0]


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def normalise(text):
    """Preserve case and model separators when sending search terms."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", " ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[\u2010-\u2015\u2212]", "-", text).split())


def card_price(card):
    # The grid and list views can repeat a price. Never substitute RRP or savings.
    prices = re.findall(r'<span data-product-price-with-tax\b[^>]*>\s*'
                        r'\$([1-9]\d{0,2}(?:,\d{3})*|\d+)\.(\d{2})\s*</span>', card)
    if len(set(prices)) != 1 or len(prices) != card.count("data-product-price-with-tax"):
        return None
    price = ".".join(prices[0]).replace(",", "")
    return price if Decimal(price) > 0 else None


def request(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", allow_abbrev=False, help="Find products by model or part")
    search.add_argument("query")
    search.add_argument("--page", type=int, default=1)
    product = commands.add_parser("product", allow_abbrev=False, help="Read one product from search")
    product.add_argument("handle")
    product.add_argument("--printer", help="Look for this model code in description and details")
    for p in (search, product):
        p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "search":
        args.query = normalise(args.query)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 ._-]{0,79}", args.query) or not 1 <= args.page <= 999:
            raise InputError("Use simple keywords or model codes and page 1–999")
        params = dict(search_query=args.query)
        if args.page > 1:
            params.update(section="product", page=args.page)
        return args, ROOT + "search.php?" + urlencode(params)
    if not HANDLE.fullmatch(args.handle) or "-" not in args.handle:
        raise InputError("Use a hyphenated product handle from search")
    if args.printer is not None:
        args.printer = normalise(args.printer)
        if not re.fullmatch(r"(?=.*\d)[A-Za-z0-9][A-Za-z0-9-]{2,39}", args.printer):
            raise InputError("Use one printer model code including digits")
    return args, ROOT + args.handle


def search_page(t, args):
    t = visible_html(t, prices=True)
    total = int(one(r'<h2 class="is-srOnly">Products \((\d+)\)</h2>', t))
    text = plain(t)
    heading = plain(one(r'<h1 class="page-heading">(.*?)</h1>', t))
    match = re.fullmatch(r"(\d+) results? for '" + re.escape(args.query) + "'", heading)
    require(match and int(match[1]) >= total, "Unexpected search terms or product count")
    # News & Information has its own pager, even when its tab is hidden.
    listing = one(r'<div id="product-listing-container"[^>]*>(.*)', t)
    listing = listing.split('<div id="search-results-content"', 1)[0]
    select = one(r'<select [^>]*id="limit"[^>]*>(.*?)</select>', listing)
    size = int(one(r'<option value="(\d+)" selected>', select))
    require(1 <= size <= 100, "Unexpected page size")
    pages = max(1, (total + size - 1) // size)
    if not total:
        news = set(re.findall(r"News & Information \((\d+)\)", text))
        require((news or {"0"}) == {match[1]}
                and not re.search(r"<title\b[^>]*>[^<]*maintenance", t, re.I)
                and not re.search(r"""rel\s*=\s*['"]next['"]""", t, re.I)
                and not re.search(r"pagination-link|unavailable|unable to load|maintenance", listing, re.I),
                "Unverified empty search or unexpected paging")
    page = args.page
    if page > pages:
        raise InputError("Page outside search results")
    if pages > 1:
        current = one(r'pagination-item--current">\s*<a [^>]*>(\d+)</a>', listing)
        require(int(current) == page, "Mismatched page number")
    for rel, expected in (("next", page + 1), ("prev", page - 1)):
        links = re.findall(r'<link rel="' + rel + r'" href="([^"]+)"', t)
        require(len(links) == int(1 <= expected <= pages), "Inconsistent search pagination")
        if links:
            parsed = urlsplit(html.unescape(links[0]))
            params = parse_qs(parsed.query)
            require(parsed.netloc == HOST and parsed.path == "/search.php" and
                    params.get("page") == [str(expected)] and params.get("search_query") == [args.query],
                    "Unexpected page link")
    grid = one(r'<ul class="productGrid [0-9]+">(.*?)<ul class="productGrid-bulkOrderFooter">', listing)
    if not total:
        require(re.fullmatch(r'\s*</ul>\s*<div class="productGrid-bulkOrderFooter-wrapper">\s*', grid),
                "Unexpected content in empty product grid")
    cards = re.findall(r"<article\b[^>]*>(.*?)</article>", grid, re.S)
    require(len(cards) == grid.count("<article") == min(size, total - size * (page - 1)), "Partial product grid")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, 1):
        try:
            href, name = one(r'<h3 class="card-title">\s*<a href="([^"]+)"[^>]*>([^<]+)</a>', card)
            url = html.unescape(href).split("?")[0]
            handle = url.removeprefix(ROOT)
            require(url.startswith(ROOT) and HANDLE.fullmatch(handle) and "-" in handle and plain(name)
                    and handle not in seen, "Unexpected product link")
        except ValueError:
            titles = re.findall(r'<h3 class="card-title">(.*?)</h3>', card, re.S)
            skipped.append(dict(position=pos, title=plain(titles[0]) if len(titles) == 1 else None))
            continue
        seen.add(handle)
        rows.append(dict(title=plain(name), handle=handle, url=url, price_aud=card_price(card)))
    require(rows or not total, "No readable products")
    return rows, dict(page=page, total=total, pages=pages, paging_complete=page == pages,
                      partial=bool(skipped), skipped_count=len(skipped), skipped_positions=[r["position"] for r in skipped],
                      skipped=skipped,
                      next_page=page + 1 if page < pages else None,
                      note=SEARCH_NOTE if rows else "No products listed. Availability unknown.")


def mentions(text, code):
    return bool(re.search(r"(?<![A-Z0-9-])" + re.escape(code) + r"(?![A-Z0-9-])", normalise(text), re.I))


def product_page(t, args):
    t = visible_html(t, prices=True)
    url = ROOT + args.handle
    require(one(r"<link rel='canonical' href='([^']+)'", t) == url, "Different product returned")
    title = plain(one(r'<h1 class="productView-title"\s*>([^<]+)</h1>', t))
    metadata = re.findall(r'<meta property="product:price:(amount|currency)" content="([^"]*)"', t)
    amounts = [value for kind, value in metadata if kind == "amount"]
    require(len(amounts) in (1, 2) and metadata == [field for value in amounts
            for field in (("amount", value), ("currency", "AUD"))]
            and all(re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", value) for value in amounts),
            "Missing or conflicting price metadata")
    prices = re.findall(r'<span data-product-price-with-tax [^>]+>\s*\$([\d,.]+)\s*</span>',
                        t.split('data-product-sku>')[0])
    shown = {value.replace(",", "") for value in prices}
    matches = [format(Decimal(value), ".2f") for value in amounts if Decimal(value) > 0
               and shown == {format(Decimal(value), ".2f")}]
    require(title and len(matches) == 1, "Missing or conflicting price")
    price = matches[0]
    sku = plain(one(r'<dd [^>]*data-product-sku>([^<]+)</dd>', t))
    table = one(r'<table class="productView-addition-table table">(.*?)</table>', t)
    fields = {}
    for key, value in re.findall(r'<div class="productView-info-value productView-info-value--cf(\w+)">(.*?)</div>',
                                 table, re.S):
        require(key not in fields and plain(value), "Empty or repeated detail")
        fields[key] = plain(value)
    require(sku and fields.get("ProductType"), "Incomplete product details")
    row = dict(title=title, url=url, price_aud=price, quick_sku=sku, details_sku=fields.get("Sku"),
               manufacturer=fields.get("Manufacturer"), cartridge_size=fields.get("CartridgeSize"),
               suitable_printers=fields.get("SuitablePrinters"), product_type=fields["ProductType"],
               colour=fields.get("Colour"), page_yield_label=fields.get("PageYield"))
    note = NOTE
    if "Sku" in fields and sku != fields["Sku"]:
        note += " Conflicting SKUs. Exact SKU unknown."
    if args.printer:
        description = plain(one(r'id="ih__desc-\d+"[^>]*>(.*?)id="ih__addition-\d+"', t))
        require(description, "Missing description")
        detail = fields.get("SuitablePrinters")
        in_text = mentions(description, args.printer)
        in_table = mentions(detail, args.printer) if detail else None
        if not (in_text or in_table):
            raise InputError("No exact printer code mention in description or Suitable Printers. Fit unknown.")
        row.update(printer=args.printer, description_mention=in_text, suitable_printers_mention=in_table)
        if in_table is not None and in_table != in_text:
            note += " Model appears in only one of the two sections."
    return [row], dict(total=1, paging_complete=True, note=note)


def render(doc):
    m = doc["meta"]
    print(f"{m['source_url']} • {m['retrieved_at']} • {m['returned']} of {m['total']} • {m['note']}")
    if "page" in m:
        print(f"Page {m['page']}/{m['pages']} • next {m['next_page'] or 'none'}")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
    for row in doc["results"]:
        print(row["title"], row["url"])
        if "handle" in row:
            price = "AUD " + row["price_aud"] if row["price_aud"] else "price unknown"
            print("  " + row["handle"], price)
        else:
            print(f"  AUD {row['price_aud']} • Quick SKU {row['quick_sku']} • Details SKU {row['details_sku'] or 'unknown'}")
            print(f"  {row['product_type']} • {row['colour'] or 'colour unknown'} • yield {row['page_yield_label'] or 'unknown'}")
            for key, label in (("manufacturer", "Manufacturer"), ("cartridge_size", "Cartridge size"),
                               ("suitable_printers", "Suitable Printers")):
                if row[key]:
                    print(f"  {label} | {row[key]}")
            if "printer" in row:
                table = row["suitable_printers_mention"]
                print(f"  {row['printer']} mentioned in description {row['description_mention']}, "
                      f"Suitable Printers {table if table is not None else 'unknown'}")


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, timeout=10, allowed_hosts={HOST}, max_bytes=6_000_000)
    if final != url:
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return body.decode("utf-8", "replace")


def main(argv):
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "CartridgesDirect Australia")

    try:
        args, url = request(argv)
        page = fetch(url)
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I)
        require("</html>" in page and "\ufffd" not in page, "Unexpected or incomplete page")
        require(not re.search(r"<title\b[^>]*>[^<]*(?:unavailable|under maintenance|error 50[0234]|"
                              r"bad gateway|gateway timeout|internal server error)", page, re.I),
                "Store unavailable")
        rows, info = (search_page if args.command == "search" else product_page)(page, args)
        doc = result_envelope(rows, dict(metadata(), **info, returned=len(rows), latest_data=None))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked, try a home connection: {exc}"
        elif exc.status == 404 and args.command == "product" and not exc.limited:
            code, message = 2, "Product handle not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid reply: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Unexpected CartridgesDirect response: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
