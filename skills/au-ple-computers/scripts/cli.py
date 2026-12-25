#!/usr/bin/env python3
"""Read PLE Computers Australia prices and delivery and collection labels."""
import argparse
import html
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://www.ple.com.au/products/"
BRANCHES = {"WA": {"Bentley", "Cockburn", "Osborne Park", "Wangara"}, "VIC": {"Dandenong"}}
NOTE = ("Storefront labels only. No stock or price timestamp, quantity, reservation or "
        "postcode-specific delivery promise. Product condition and promotion validity unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def branches(page):
    groups = re.findall(r'<div class="viStoreStockState">([^<]+)</div><ul class="viStoreStockList">(.*?)</ul>',
                        page, re.S)
    require(len(groups) == len(BRANCHES) == page.count('class="viStoreStockList"')
            and {key for key, _ in groups} == set(BRANCHES), "Changed store groups")
    rows = []
    for state, group in groups:
        entries = re.findall(r'<li class="viStoreStockItem viStoreStockItem--([a-z]+)">'
                             r'<span class="viStoreStockName">([^<]+)</span>'
                             r'<span class="viStoreStockStatus">(.*?)</span>.*?</li>', group, re.S)
        require(len(entries) == group.count("<li") == len(BRANCHES[state])
                and {name for _, name, _ in entries} == BRANCHES[state], "Incomplete store list")
        for kind, name, raw in entries:
            label = plain(raw)
            require(label and kind in ("in", "out", "wait") and (kind == "in") == (label == "In stock")
                    and (kind == "out") == (label == "Out of stock"), "Ambiguous store label")
            rows.append(dict(state=state, branch=name, click_and_collect=label))
    require(len(rows) == page.count('class="viStoreStockName"'), "Unexpected additional branches")
    return rows


def parse(text, code):
    require("</html>" in text and "\ufffd" not in text, "Incomplete PLE page")
    empty_page.whole_list(text)
    if "404 The page you requested could not be found!" in empty_page.visible(text):
        raise InputError("Product code not found (PLE error page)")
    item = empty_page.no_error(json.loads(one(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', text)))
    page = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    sku = item["sku"]
    offer = item["offers"]
    url = one(r'property="og:url" content="([^"]+)"', page)
    title = plain(one(r'property="og:title" content="([^"]+)"', page))
    require(url.startswith(ROOT + code + "/") and offer["url"] == url and item["@type"] == "Product"
            and title and title == item["name"]
            and isinstance(sku, str) and re.fullmatch(r"[A-Z0-9]{1,10}-" + code, sku)
            and sku in plain(page),
            "Wrong product returned")
    model = item["mpn"]
    require(isinstance(model, str) and model.strip(), "Missing model number")
    visible = re.findall(r'<div>Model Number</div>([^<]+)</div>', page)
    require(not visible or [plain(m) for m in visible] == [model], "Model number mismatch")
    price = offer["price"]
    display = one(r'<div class="viPriceCurrencySymbol">\$</div>([\d,.]+)</div>', page)
    require(offer["@type"] == "Offer" and offer["priceCurrency"] == "AUD"
            and re.fullmatch(r"[0-9]+\.[0-9]{2}", price) and Decimal(price) > 0
            and display in {price, format(Decimal(price), ",.2f"), format(Decimal(price), ",.2f").removesuffix(".00")},
            "Inconsistent AUD price")
    tabs = re.findall(r'<span class="viFulfilTabTitle">([^<]+)</span>'
                      r'<span class="viFulfilTabSummary [^"]+">([^<]+)</span>', page)
    require([plain(k) for k, _ in tabs] == ["Delivery", "Click & Collect"], "Changed fulfilment options")
    delivery, pickup = [plain(v) for _, v in tabs]
    rows = branches(page)
    count = sum(r["click_and_collect"] == "In stock" for r in rows)
    expected = f"In stock at {count} store" + ("s" if count != 1 else "")
    require(delivery and pickup and (pickup == expected if count else "In stock" not in pickup),
            "Inconsistent collection summary")
    return rows, dict(title=title, product_url=url, ple_code=sku, model_number=model, price_aud=price,
                      delivery=delivery, collection_summary=pickup, total_branches=len(rows),
                      latest_data=None, paging_complete=True, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", help="six digits with optional SKU prefix such as PLE- or BB-")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "PLE Computers Australia", licence="© PLE Computers Pty Ltd. All rights reserved.")

    try:
        match = re.fullmatch(r"(?:[A-Z0-9]{1,10}-)?([0-9]{6})", parser.parse_args(argv).code.strip().upper())
        if not match:
            raise InputError("Supply the six-digit PLE code")
        number = match.group(1)
        url += number
        page = nzfetch.fetch_text(url, allowed_hosts={"www.ple.com.au"}, timeout=12, max_bytes=4_000_000, same_page=True)
        rows, info = parse(page, number)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Product code not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify PLE product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{meta['product_url']} • {meta['retrieved_at']} • {NOTE}")
        print(f"{meta['title']} • {meta['ple_code']} • {meta['model_number']} • AUD {meta['price_aud']}")
        print(f"Delivery {meta['delivery']} • Click & Collect {meta['collection_summary']} • {len(rows)} stores listed")
        for row in rows:
            print(row["state"], row["branch"], row["click_and_collect"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
