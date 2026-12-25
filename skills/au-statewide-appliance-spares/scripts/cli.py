#!/usr/bin/env python3
"""Check an Australian Statewide Appliance Spares product link or slug."""
import argparse
from datetime import datetime, date
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.statewideapp.com.au"
ROOT = "https://" + HOST + "/"
OWNER = "Statewide Appliance Spares"
NOTE = ("Single listed item or pack. Currency depends on the storefront. No quantity discounts, "
        "fit checks, GST assumptions, stock quantities or delivery estimates. Listing date unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plain(text):
    return " ".join(html.unescape(text).split())


class VisiblePage(HTMLParser):
    """Exclude hidden, superseded and scripted content before matching storefront fields."""

    def __init__(self):
        super().__init__()
        self.hidden = []
        self.parts = []
        self.products = []
        self.product_script = False

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        style = re.sub(r"\s+", "", (fields.get("style") or "").lower())
        if not self.hidden and tag == "script" and fields.get("type") == "application/ld+json":
            self.product_script = True
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        if (self.hidden or tag in {"del", "s", "strike", "script", "template", "style", "noscript"}
                or "hidden" in fields or fields.get("aria-hidden") == "true"
                or {"hidden", "line-through", "d-none"}.intersection((fields.get("class") or "").split())
                or re.search(r"display:none|visibility:hidden|line-through|(?:^|;)opacity:(?:0+(?:\.0+)?|\.0+)%?(?:!|;|$)", style)):
            self.hidden.append(tag)
        else:
            self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == "script":
            self.product_script = False
        if self.hidden:
            if tag in self.hidden:
                del self.hidden[len(self.hidden) - 1 - self.hidden[::-1].index(tag):]
        else:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if self.product_script:
            obj = empty_page.no_error(json.loads(data))
            if isinstance(obj, dict) and obj.get("@type") == "Product":
                self.products.append(obj)
        elif not self.hidden:
            self.parts.append(html.escape(data, quote=False))


def parse(page, url):
    require("</html>" in page and re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [url],
            "Unconfirmed or incomplete page")
    parser = VisiblePage()
    parser.feed(page)
    parser.close()
    require(len(parser.products) == 1, "Expected one product")
    product, = parser.products
    offer = product["offers"]
    text = "".join(parser.parts)
    sku = product["sku"]
    require(product["url"] == offer["url"] == url and offer["@type"] == "Offer"
            and sku == offer["sku"] and isinstance(sku, str) and sku.strip(), "Product link or SKU mismatch")
    heading, = re.findall(r"<h1\b[^>]*>([^<>]+)</h1>", text)
    part, = re.findall(r">Part Number:</span>\s*<span[^>]*>([^<>]+)</span>", text)
    # The structured name sometimes appends a model code to the storefront heading.
    name = " ".join(product["name"].split())
    require((name == plain(heading) or name.startswith(plain(heading) + " ")) and plain(part) == sku
            and plain(heading).startswith(sku + " ") and "\ufffd" not in plain(heading), "Unverified product identity")
    currency = offer["priceCurrency"]
    require(currency in ("AUD", "NZD"), "Unknown price currency")
    amount, = re.findall(r'<h4 class="[^"]*\bprice\b[^"]*">([^<>]+)</h4>', text)
    match = re.fullmatch(r"\$([0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(\.[0-9]{2})( NZ)?", plain(amount))
    require(match and bool(match[3]) == (currency == "NZD"), "Price or currency label mismatch")
    price = match[1].replace(",", "") + match[2]
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", offer["price"])
            and Decimal(price) == Decimal(offer["price"]) > 0, "Inconsistent price")
    until = offer["priceValidUntil"]
    zone = ZoneInfo("Australia/Sydney") if currency == "AUD" else NZ
    require(date.fromisoformat(until) >= datetime.now(zone).date(), "Expired offer")
    statuses = re.findall(r'<span class="text-black text text-\[15px\] [^"]*font-bold">([^<>]+)</span>', text)
    status = plain(statuses[0]) if len(statuses) == 1 else None
    if not status or "\ufffd" in status or ((status == "In Stock") != (offer.get("availability") == "https://schema.org/InStock")):
        status = None
    previous = re.findall(r">\s*Replaces Part Numbers:\s*</span>\s*([^<>]+)</span>", text)
    replaced = plain(previous[0]) if len(previous) == 1 else ""
    if "\ufffd" in replaced:
        replaced = ""
    unknown = []
    if not replaced and "Replaces Part Numbers" in text:
        unknown.append("replaces")
    if not status:
        unknown.append("availability")
    return dict(name=plain(heading), part_number=sku, replaces=replaced or None, price=price,
                currency=currency, price_valid_until=until, availability=status, url=url), unknown


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Exact product URL or hyphenated product slug")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        slug = parser.parse_args(argv).product.removeprefix(ROOT)
        if not re.fullmatch(r"(?=.{3,220}$)[a-z0-9]+(?:-[a-z0-9]+)+", slug):
            raise Invalid("Supply the exact Statewide product URL or hyphenated slug")
        url += slug
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_500_000, same_page=True)
        row, unknown = parse(page, url)
        meta = provenance(url, OWNER, licence="Copyright Statewide Appliance Spares. All rights reserved.")
        meta.update(latest_data=None, total=1, returned=1, paging_complete=True,
                    unknown_fields=unknown, partial=bool(unknown), note=NOTE)
        return result_envelope([row], meta)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            if exc.status == 404 and not exc.limited:
                code = 2
            elif not isinstance(exc, (nzfetch.ResponseTooLarge, nzfetch.UnexpectedReply)):
                code = 5
        prefix = {4: "network error: blocked, try a home connection: ", 5: "network error: ",
                  6: "Cannot verify Statewide product: "}
        return error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        row, = data["results"]
        print(m["source_url"], "retrieved", m["retrieved_at"], NOTE)
        print(row["name"], "| part", row["part_number"], "| replaces", row["replaces"] or "unknown")
        print(row["currency"], row["price"], "valid until", row["price_valid_until"], "|", row["availability"] or "unknown")
        if m["partial"]:
            print("Partial. Unknown fields", ", ".join(m["unknown_fields"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
