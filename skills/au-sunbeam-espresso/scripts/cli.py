#!/usr/bin/env python3
"""Read Sunbeam Australia espresso models and selected numeric specifications."""
import argparse
from collections import Counter
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.sunbeam.com.au"
ROOT = f"https://{HOST}"
URL = ROOT + "/kitchen-home/coffee-machines/espresso-coffee-machines"
CREDIT = "© Newell Australia Pty Ltd or its affiliates. Personal non-commercial use only."
NOTE = ("Sunbeam catalogue prices. GST basis, stock, price dates and dimension axis order unknown. "
        "Net / Gross Weight is a separate label and may not specify which weight it represents.")
WITHDRAWN = re.compile(r"<(?:del|strike|s|template)\b|line-through|display\s*:\s*none|"
                       r"visibility\s*:\s*hidden|<[^>]*\shidden(?:[=>\s])", re.I)
FIELDS = {
    "Dimensions": r"[0-9]+ x [0-9]+ x [0-9]+mm",
    "Weight": r"[0-9]+(?:\.[0-9]+)?kg",
    "Net / Gross Weight": r"[0-9]+(?:\.[0-9]+)?kg",
    "Wattage": r"[0-9]+(?:\s*[-–]\s*[0-9]+)?W",
    "Water Tank": r"[0-9]+(?:\.[0-9]+)?(?:L|ml)",
}
OPTIONAL = {
    "Cord Length": r"[0-9]+mm",
    "Group Head": r"[0-9]+mm(?:; stainless steel| Commercial Size)?",
    "Heating System": r"(?:Dual |Twin )?Thermoblock",
    "Pump Pressure": r"(?:Italian Designed )?[0-9]+ Bar(?: Pump)?",
    "Capacity / Size": r"[0-9]+(?:\.[0-9]+)?(?:L|ml)",
}


def normalise(text):
    """Normalise pasted text while preserving SKU separators."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", "-", text).split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def same_page(url, other):
    requested, actual = urlsplit(url), urlsplit(other)
    return (actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443)
            and actual.path.removesuffix("/") == requested.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(requested.query, keep_blank_values=True))


def canonical_matches(page, url):
    links = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    return len(links) == 1 and same_page(url, links[0])


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
    if not same_page(url, final):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plain(source):
    return " ".join(html.unescape(source).split())


def without_comments(source):
    visible = re.sub(r"<!--.*?-->", "", source, flags=re.S)
    require("<!--" not in visible, "Unterminated comment")
    return visible


def price(block):
    (amount, label), = re.findall(
        r'data-price-amount="([0-9]+(?:\.[0-9]{1,2})?)"\s+data-price-type="finalPrice"[^>]*>'
        r'\s*<span class="price">AUD\s+([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})</span>', block)
    value = label.replace(",", "")
    require(block.count('data-price-type="finalPrice"') == 1 and
            Decimal(amount) == Decimal(value) > 0 and not WITHDRAWN.search(block), "Unverified price")
    return value


def card(block, sku, url):
    block = visible_html(block)
    require(re.fullmatch(r"[A-Z0-9]{4,16}", sku) and re.fullmatch(re.escape(ROOT) + r"/[a-z0-9-]+", url)
            and re.findall(r'data-bv-product-id="([^"]+)"', block) == [sku]
            and re.findall(r'data-bv-redirect-url="([^"]+)"', block) == [url], "Item mismatch")
    title, = re.findall(r'<h2 class="product name product-item-name">([^<>]+)</h2>', block)
    badges = re.findall(r'<span class="od-productlabel-(?:hover-)?text">(.*?)</span>', block, re.S)
    require(len(badges) == block.count("od-productlabel-text") + block.count("od-productlabel-hover-text"),
            "Changed model label")
    labels = [plain(re.sub(r"<[^>]*>", "", badge)) for badge in badges]
    require(all(text and "\ufffd" not in text for text in labels), "Unreadable model label")
    require(plain(title) and "\ufffd" not in plain(title) and "\ufffd" not in block, "Unreadable model")
    return dict(model=sku, name=plain(title), url=url, price_aud=price(block),
                labels=list(dict.fromkeys(labels)))


class VisibleItems(HTMLParser):
    """Record positions of visible catalogue items and product tables."""

    def __init__(self, source):
        super().__init__()
        self.lines = [0] + [m.end() for m in re.finditer("\n", source)]
        self.visible = set()
        self.hidden = []
        self.spec_trigger = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        fields = dict(attrs)
        markup = self.get_starttag_text()
        # Sunbeam opens this initially collapsed panel via a visible Specifications tab.
        if (self.spec_trigger and tag == "div" and fields.get("id") == "specifications"
                and fields.get("data-role") == "content" and fields.get("style") == "display: none;"):
            markup = markup.replace('style="display: none;"', "")
        if (self.hidden or tag == "noscript" or WITHDRAWN.search(markup)
                or fields.get("aria-hidden") == "true"):
            self.hidden.append(tag)
        elif tag == "a" and fields.get("href") == "#specifications" and fields.get("data-toggle") == "trigger":
            self.spec_trigger = True
        elif tag in {"li", "table"} or (tag == "div" and fields.get("class") == "message info empty"):
            line, col = self.getpos()
            self.visible.add(self.lines[line-1] + col)

    def handle_endtag(self, tag):
        if tag in self.hidden:
            del self.hidden[len(self.hidden) - 1 - self.hidden[::-1].index(tag):]


def page_data(page, url, number, offset, expected):
    clean = without_comments(page)
    require(clean.count("</html>") == 1 and canonical_matches(clean, url),
            "Incomplete or different espresso category")
    visible = VisibleItems(page).visible
    cards = re.finditer(r'<li\b[^>]*\bclass="item product product-item\b[^>]*>.*?</li>', page, re.S)
    # Strip comments before reading or counting identifiers, preserving grid positions.
    blocks = [without_comments(match[0]) if match.start() in visible else "" for match in cards]
    if 'class="message info empty"' in clean:
        # Styles and scripts on the live empty page reference product cards too.
        page = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", clean, flags=re.I | re.S)
        message, = re.finditer(r'<div class="message info empty">\s*<div>We can&#039;t find products '
                               r'matching the selection\.</div>\s*</div>', page)
        main = page.find('<main id="maincontent"')
        require(number == 1 and not blocks and message.start() in VisibleItems(page).visible
                and re.search(r'<h1 class="category-name">\s*Espresso Coffee Machines\s*</h1>', page)
                and 0 <= main < message.start() < page.find("</main>")
                and not re.search(r"""toolbar-number|product-item|rel=['"]next|unavailable|unable to load""", page, re.I),
                "Inconsistent empty grid")
        return [], 0, None
    first, last, total = map(int, re.findall(r'<span class="toolbar-number">([0-9]+)</span>', clean))
    require(first == offset+1 and first <= last <= total and expected in (None, total)
            and len(blocks) == last-first+1
            and clean.count('class="product-item-link"') <= len(blocks), "Inconsistent grid count")
    following = URL + f"?p={number+1}" if last < total else None
    require(re.findall(r'<link rel="next" href="([^"]+)"', clean) == ([following] if following else []),
            "Inconsistent next page")
    return blocks, total, following


def directory(meta):
    url, total, blocks, pages = URL, None, [], []
    while url and len(pages) < 8:
        try:
            batch, total, following = page_data(fetch(url), url, len(pages)+1, len(blocks), total)
        except (ValueError, nzfetch.FetchError) as exc:
            if not blocks:
                raise
            meta["page_error"] = str(exc)
            if isinstance(exc, nzfetch.RateLimited):
                meta["retry_after"] = exc.retry_after
            break
        pages.append(url)
        blocks.extend(batch)
        url = following
    sku_pattern = r'<div class="product sku product-item-sku"[^>]*>\s*([^<>\s]+)\s*</div>'
    link_pattern = r'class="product-item-link"\s+href="([^"]+)"'
    skus = Counter(x for block in blocks for x in re.findall(sku_pattern, block))
    links = Counter(x for block in blocks for x in re.findall(link_pattern, block))
    rows, skipped, skipped_models = [], [], []
    for pos, block in enumerate(blocks, 1):
        codes = re.findall(sku_pattern, block)
        try:
            sku, = codes
            link, = re.findall(link_pattern, block)
            require(skus[sku] == links[link] == 1, "Duplicate item")
            rows.append(card(block, sku, link))
        except ValueError:
            skipped.append(pos)
            skipped_models.append(codes[0] if len(codes) == 1 and re.fullmatch("[A-Z0-9]{4,16}", codes[0])
                                  else f"position {pos}")
    meta.update(total=total, pages=pages, paging_complete=url is None, next_page=url,
                partial=bool(skipped or url), skipped_positions=skipped, skipped_count=len(skipped),
                skipped_models=skipped_models, unread_count=total-len(blocks))
    require(rows or total == 0, "No verified espresso models")
    return rows


def specifications(page, row):
    page = without_comments(page)
    require(page.count("</html>") == 1 and canonical_matches(page, row["url"]),
            "Incomplete or different model page")
    info, = re.findall(r'<div class="product-info-price">(.*?)<div id="description-tabs"', page, re.S)
    require(re.findall(r'Model Number:\s*</span>\s*<span>([^<>]+)</span>', info) == [row["model"]]
            and price(info) == row["price_aud"], "Product and grid disagree")
    visible = VisibleItems(page).visible
    tables = list(re.finditer(r'<div class="product-preferences-wrapper"[^>]*>\s*(<table\b[^>]*>)(.*?)</table>',
                              page, re.S))
    require(len(tables) == 2, "Changed specification tables")
    values = {}
    for match in tables:
        if match.start(1) not in visible:
            continue
        table = match[2]
        require(not WITHDRAWN.search(table), "Withdrawn specifications")
        cells = re.findall(r'<tr>\s*<th>([^<>]+)</th>\s*<td>(.*?)</td>\s*</tr>', table, re.S)
        require(len(cells) == table.count("</tr>") > 0, "Incomplete specification table")
        for key, value in cells:
            values.setdefault(plain(key), []).append(plain(value))
    require(values.get("SKU") == [row["model"]], "Specification model mismatch")
    specs = {}
    for label, pattern in (FIELDS | OPTIONAL).items():
        if label in OPTIONAL and label not in values:
            continue
        cell = set(values.get(label, []))
        value = next(iter(cell)) if len(cell) == 1 else ""
        specs[label] = value if re.fullmatch(pattern, value) else None
    require(any(specs[k] for k in FIELDS), "No verifiable measurements")
    return specs


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", nargs="?", help="Exact model number, omit for the category")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Sunbeam Australia", licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        if args.model is not None:
            args.model = normalise(args.model).replace("-", "").replace(" ", "")
        if args.model is not None and not re.fullmatch("[a-zA-Z0-9]{4,16}", args.model):
            raise Invalid("Enter a model number")
        rows = directory(meta)
        if args.model and rows:
            rows = [r for r in rows if r["model"] == args.model.upper()]
            if not rows:
                require(not meta["partial"], "No verified match in incomplete listing")
                raise Invalid("No matching model in the espresso category")
            meta["product_url"] = rows[0]["url"]
            specs = specifications(fetch(rows[0]["url"]), rows[0])
            rows[0]["specifications"] = specs
            meta["unknown_fields"] = [k for k, v in specs.items() if v is None]
            meta["partial"] |= bool(meta["unknown_fields"])
        meta.update(provenance(URL, "Sunbeam Australia", licence=CREDIT))
        meta.update(latest_data=None, returned=len(rows), note=NOTE)
        if not rows:
            meta["note"] += " No espresso models listed. Availability is unknown."
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Could not verify Sunbeam espresso listing: {exc}"
    return error_envelope(code, message, meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, URL, m["retrieved_at"], m["note"])
        print(m["returned"], "of", m["total"], "paging complete", m["paging_complete"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped_models"],
                  "positions", m["skipped_positions"], "unread", m["unread_count"],
                  "next", m["next_page"], m.get("page_error", ""))
        for row in doc["results"]:
            print(row["model"], row["name"], "AUD", row["price_aud"], *row["labels"], row["url"])
            for key, value in row.get("specifications", {}).items():
                print(key, value or "unknown")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
