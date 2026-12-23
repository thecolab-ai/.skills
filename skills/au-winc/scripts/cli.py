#!/usr/bin/env python3
"""Read a public Winc Australia product page."""
import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.winc.com.au/main-catalogue-productdetail/"
NOTE = ("Undated guest stock label before postcode selection. Stock location, counting unit, "
        "delivery and prices unknown. Listed models only, no assurance of fit.")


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


def specifications(page, code):
    base = "pdpp_prodinfo_spectable"
    groups = page.split(f'class="{base}"')[1:]
    require(groups, "Missing specification tables")
    fields, models = [], []
    names = []
    for group in groups:
        section = plain(one(r'class="pdpp_prodinfo_spectable__header"\s*>([^<]+)</div>', group))
        require(section and section not in names, "Ambiguous specification section")
        names.append(section)
        cells = re.findall(r'class="pdpp_prodinfo_spectable__row-attr"\s*>((?:(?!</div>).)*)</div>\s*'
                           r'<div class="pdpp_prodinfo_spectable__row-val"[^>]*>((?:(?!</div>).)*)</div>',
                           group, re.S)
        require(cells and len(cells) == group.count(base + '__row"') == group.count(base + '__row-attr')
                == group.count(base + '__row-val'), "Broken specification row")
        for a, b in cells:
            key, value = plain(a), plain(b)
            if section == "Compatible models":
                require(key, "Empty model")
                models.extend([key, value] if value else [key])
            else:
                require(key and value, "Blank specification")
                fields.append(dict(section=section, label=key, value=value))
    require("Codes" in names and len(fields) == page.count(
        base + '__row-attr') - (len(models) + 1) // 2, "Incomplete specifications")
    codes = [(f["label"], f["value"]) for f in fields if f["section"] == "Codes"]
    require(len(codes) == 2 and dict(codes).get("Product Code") == code and
            dict(codes).get("Manufacturer Code") == plain(one(r'itemprop="manufacturer" content="([^"]+)"', page)),
            "Product or manufacturer code mismatch")
    return fields, models or None


class StockVisibility(HTMLParser):
    """Only trust a stock span when its enclosing elements are visible."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.labels = []

    def handle_starttag(self, tag, attrs):
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"}:
            return
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        style = re.sub(r"\s+", "", (attrs.get("style") or "").lower())
        hidden = (tag in {"s", "del", "strike", "template", "noscript"} or "hidden" in attrs
                  or (attrs.get("aria-hidden") or "").lower() == "true"
                  or {"hidden", "d-none", "line-through"}.intersection(classes)
                  or re.search(r"display:none|visibility:(hidden|collapse)|line-through|opacity:0(?:;|!|$)", style))
        self.stack.append((tag, classes, bool(hidden)))
        if tag == "span" and "pdp_tick" in classes:
            if any("pdpp_etd_stock__postcode_stock" in names for _, names, _ in self.stack):
                self.labels.append(not any(flag for _, _, flag in self.stack))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def parse(text, url):
    require("</html>" in text and "\ufffd" not in text, "Incomplete Winc page")
    page = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    code = url.split("/")[-1]
    title = plain(one(r'<h1 class="pdpp_header__desc"\s*>(.*?)</h1>', page))
    require(title and one(r'rel="canonical" href="([^"]+)"', page) == url
            and one(r'itemprop="sku" content="([^"]+)"', page) == code, "Wrong product returned")
    unit = plain(one(r'class="price_panel__item_uom"\s*>([^<]+)</div>', page))
    block = one(r'class="pdpp_etd_stock__postcode_stock"[^>]*>(.*?)<div class="pdpp_etd_stock__delivery"', page)
    prompt = "Enter a postcode for estimated delivery date"
    require(unit and prompt in block, "Missing guest unit or context")
    if 'class="pdp_ticks"' in block:
        ticks = one(r'class="pdp_ticks"[^>]*>(.*?)</div>', block)
        require(plain(ticks), "Missing stock label")
        # Only quote a plain label in the observed stock layout. Flattening
        # arbitrary markup would turn deleted or hidden text into a count.
        label = re.fullmatch(
            r'\s*</a>\s*</div>\s*<div\s*>\s*<div class="pdp_ticks"\s*>\s*'
            r'<span class="pdp_tick\s*"\s*>([^<]+)</span>\s*</div>\s*</div>\s*</div>\s*',
            block.partition(prompt)[2])
        visibility = StockVisibility()
        visibility.feed(page)
        visibility.close()
        stock = plain(label[1]) if label and visibility.labels == [True] else None
    else:
        require(plain(block) == prompt, "Unrecognised stock label")
        stock = None
    rows, models = specifications(page, code)
    return rows, dict(title=title, product_code=code, sales_unit=unit, guest_stock_label=stock,
                      compatible_models=models, total_specifications=len(rows),
                      latest_data=None, paging_complete=True, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Winc product URL or slug/eight-digit-code")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Winc Australia", licence="© Winc Australia. No open licence identified.")

    try:
        product = parser.parse_args(argv).product.removeprefix(ROOT)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,299}/[0-9]{8}", product):
            raise InputError("Supply the unmodified Winc product link or slug/eight-digit-code")
        url += product
        page = nzfetch.fetch_text(url, allowed_hosts={"www.winc.com.au"}, timeout=15, max_bytes=4_000_000)
        rows, info = parse(page, url)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"Blocked or limited. Try a home connection later: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Product not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Winc product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(f"{meta['title']} • {meta['sales_unit']} • {meta['guest_stock_label'] or 'stock unknown'}")
        print("Compatible models:", ", ".join(meta["compatible_models"] or ["unknown"]))
        print(f"{len(rows)} specification rows")
        for row in rows:
            print(row["section"], row["label"], row["value"], sep=" | ")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
