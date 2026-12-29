#!/usr/bin/env python3
"""Read a public Winc Australia product page."""
import argparse
import html
import json
import re
import sys
from urllib.parse import parse_qsl, urlsplit
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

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


def specifications(page, code, visibility):
    base = "pdpp_prodinfo_spectable"
    groups = page.split(f'class="{base}"')[1:]
    require(groups, "Missing specification tables")
    fields, models, skipped = [], [], []
    names = []
    row_marker = f'class="{base}__row"'
    require(len(visibility.rows) == page.count(row_marker), "Ambiguous specification rows")
    visible_rows = iter(visibility.rows)
    prefix = page.split(f'class="{base}"', 1)[0]
    require(base + "__row" not in prefix, "Orphan specification")
    for group in groups:
        section = plain(one(r'class="pdpp_prodinfo_spectable__header"\s*>([^<]+)</div>', group))
        require(section and "\ufffd" not in section and section not in names, "Ambiguous specification section")
        names.append(section)
        before, *rows = group.split(row_marker)
        require(base + "__row" not in before, "Orphan specification cells")
        require(rows, "Missing specification rows")
        for number, row in enumerate(rows, 1):
            labels = re.findall(r'class="pdpp_prodinfo_spectable__row-attr"\s*>(.*?)</div>', row, re.S)
            values = re.findall(r'class="pdpp_prodinfo_spectable__row-val"[^>]*>(.*?)</div>', row, re.S)
            key = plain(labels[0]) if len(labels) == 1 else ""
            value = plain(values[0]) if len(values) == 1 else ""
            if (not next(visible_rows) or not key or len(values) != 1 or (not value and section != "Compatible models")
                    or re.search(r"<(?:del|s|strike|div)\b|\ufffd", labels[0] + values[0], re.I)):
                require(section != "Codes", "Broken product code")
                skipped.append(f"{section} row {number} {key or '(unlabelled)'}")
                continue
            if section == "Compatible models":
                models.extend([key, value] if value else [key])
            else:
                fields.append(dict(section=section, label=key, value=value))
    require("Codes" in names, "Missing product codes")
    codes = [(f["label"], f["value"]) for f in fields if f["section"] == "Codes"]
    require(len(codes) == 2 and dict(codes).get("Product Code") == code and
            dict(codes).get("Manufacturer Code") == plain(one(r'itemprop="manufacturer" content="([^"]+)"', page)),
            "Product or manufacturer code mismatch")
    return fields, models or None, skipped


class ProductVisibility(HTMLParser):
    """Track hidden labels and rows, including markup inside a specification."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.labels = []
        self.brands = []
        self.rows = []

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
        if "pdpp_header__brand" in classes:
            self.brands.append(not any(flag for _, _, flag in self.stack))
        if "pdpp_prodinfo_spectable__row" in classes:
            self.rows.append(not any(flag for _, _, flag in self.stack))
        elif hidden and any("pdpp_prodinfo_spectable__row" in names for _, names, _ in self.stack):
            self.rows[-1] = False
        if tag == "span" and "pdp_tick" in classes:
            if any("pdpp_etd_stock__postcode_stock" in names for _, names, _ in self.stack):
                self.labels.append(not any(flag for _, _, flag in self.stack))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def parse(text, url):
    text = visible_html(text, retain_hidden=r'\b(?:pdpp_(?:etd_stock|prodinfo_spectable)|pdp_tick)\w*\b')
    require("</html>" in text, "Incomplete Winc page")
    page = re.sub(r"<!--.*?-->|<(script|style|svg|template)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    visibility = ProductVisibility()
    visibility.feed(page)
    visibility.close()
    code = url.split("/")[-1]
    title = plain(one(r'<h1 class="pdpp_header__desc"\s*>(.*?)</h1>', page))
    require(title and "\ufffd" not in title and one(r'rel="canonical" href="([^"]+)"', page).rstrip("/") == url.rstrip("/")
            and one(r'itemprop="sku" content="([^"]+)"', page) == code, "Wrong product returned")
    brands = re.findall(r'class="pdpp_header__brand"\s*>([^<]+)</div>', page)
    brand = plain(brands[0]) if len(brands) == 1 else None
    brand_tags = re.findall(r'itemprop="brand" content="([^"]+)"', page)
    if not brand or "\ufffd" in brand or visibility.brands != [True] or [plain(tag) for tag in brand_tags] != [brand]:
        brand = None
    unit = plain(one(r'class="price_panel__item_uom"\s*>([^<]+)</div>', page))
    block = one(r'class="pdpp_etd_stock__postcode_stock"[^>]*>(.*?)<div class="pdpp_etd_stock__delivery"', page)
    prompt = "Enter a postcode for estimated delivery date"
    require(unit and prompt in block and "\ufffd" not in unit + block, "Missing or damaged guest unit or context")
    if 'class="pdp_ticks"' in block:
        ticks = one(r'class="pdp_ticks"[^>]*>(.*?)</div>', block)
        require(plain(ticks), "Missing stock label")
        # Only quote a plain label in the observed stock layout. Flattening
        # arbitrary markup would turn deleted or hidden text into a count.
        label = re.fullmatch(
            r'\s*</a>\s*</div>\s*<div\s*>\s*<div class="pdp_ticks"\s*>\s*'
            r'<span class="pdp_tick\s*"\s*>([^<]+)</span>\s*</div>\s*</div>\s*</div>\s*',
            block.partition(prompt)[2])
        stock = plain(label[1]) if label and visibility.labels == [True] else None
    else:
        require(plain(block) == prompt, "Unrecognised stock label")
        stock = None
    rows, models, skipped = specifications(page, code, visibility)
    return rows, dict(title=title, brand=brand, product_code=code, sales_unit=unit, guest_stock_label=stock,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                      compatible_models=models, total_specifications=len(rows),
                      latest_data=None, paging_complete=True, note=NOTE)


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                       allowed_hosts={"www.winc.com.au"}, timeout=15, max_bytes=4_000_000)
    actual, expected = urlsplit(final), urlsplit(url)
    if (actual.hostname != expected.hostname or actual.path.rstrip("/") != expected.path.rstrip("/")
            or any(not k.startswith("utm_") for k, _ in parse_qsl(actual.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested product")
    return raw.decode("utf-8", "replace")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Winc product URL or slug/eight-digit-code")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Winc Australia", licence="© Winc Australia. No open licence identified.")

    try:
        product = parser.parse_args(argv).product.strip().removeprefix(ROOT).removesuffix("/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,299}/[0-9]{8}", product):
            raise InputError("Supply the unmodified Winc product link or slug/eight-digit-code")
        url += product
        page = fetch_page(url)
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
        if meta["brand"]:
            print("Brand", meta["brand"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        print("Compatible models:", ", ".join(meta["compatible_models"] or ["unknown"]))
        print(f"{len(rows)} specification rows")
        for row in rows:
            print(row["section"], row["label"], row["value"], sep=" | ")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
