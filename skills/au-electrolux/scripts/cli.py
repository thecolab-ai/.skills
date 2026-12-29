#!/usr/bin/env python3
"""Look up Electrolux Australia Compatible Products model lists by accessory page URL for laundry kits, vacuum filters and other parts. Personal use only. No fit verdicts or prices."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.electrolux.com.au/"
NOTE = ("Personal non-commercial use only. Undated Compatible Products list only. Other models unknown. "
        "Listing does not establish fit or compatibility between two appliances.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def visible(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def model_key(text):
    # Only strip enclosing quotes. Internal punctuation and repeated dashes
    # distinguish identifiers. Compatibility folding would turn ² into 2.
    text = html.unescape(text).strip().strip("\"'‘’“”").strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s*[-\u2010-\u2015\u2212]\s*", "-", text.lower())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


class PageLinks(HTMLParser):
    has_next = False

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "area", "link"}:
            for name, value in attrs:
                if name == "rel" and value and "next" in value.lower().split():
                    self.has_next = True


def has_next_page(page):
    links = PageLinks()
    try:
        links.feed(page)
        links.close()
    except AssertionError as exc:
        raise ValueError("Malformed HTML declaration") from exc
    return links.has_next


def parse(page, url, model):
    page = visible_html(page)
    page = re.sub(r"<script\b.*?</script>|<!--.*?-->", "", page, flags=re.S | re.I)
    require(page.rstrip().endswith("</html>") and "\ufffd" not in page, "Incomplete response")
    if has_next_page(page):
        raise ValueError("Unexpected pagination. Source may be incomplete.")
    code = url.split("/")[-2].upper()
    name = visible(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    title = html.unescape(one(r'<meta property="og:title" content="([^"]+)"', page))
    require(one(r'<link rel="canonical" href="([^"]+)"', page) == url and name
            and title == f"{name} - {code}", "Accessory or page changed")
    require(page.count(' id="compatibleProducts"') == 1, "No verified Compatible Products table. Fit unknown.")
    section = one(r' id="compatibleProducts"(.*?)data-id="specifications"', page)
    require(visible(one(r'<h2[^>]*>(.*?)</h2>', section)) == "Compatible Products"
            and visible(one(r'class="compatible-products__content-title">(.*?)</div>', section)) == "Model",
            "Changed compatible model headings")
    _, *blocks = section.split('class="compatible-products__item compatible-products-item">')
    require(blocks, "No verifiable model rows. Compatibility unknown.")
    require(len(blocks) == page.count('class="compatible-products__item')
            == page.count(' compatible-products-item">'),
            "Unrecognised model row boundaries")
    for field in ('class="compatible-products-item__model"', 'class="compatible-products-item__name"'):
        require(page.count(field) == sum(block.count(field) for block in blocks),
                "Model data outside the verified list")
    candidates, issues = [], []
    counts = Counter()
    for i, block in enumerate(blocks, 1):
        where = f"row {i}"
        try:
            path, number = one(r'class="compatible-products-item__model"><a href="(/[^"]+)">([^<]+)</a></div>', block)
            key = model_key(number)
            require(re.fullmatch(r"[a-z0-9][a-z0-9-]*", key), "invalid model")
            counts[key] += 1
            where += f" ({html.unescape(number)})"
            label = visible(one(r'class="compatible-products-item__name">(.*?)</div>', block))
            require(label and block.count('class="compatible-products-item__model"') == 1
                    and block.count('class="compatible-products-item__name"') == 1
                    and re.fullmatch(r"(?:/[a-z0-9-]+){3}/", path)
                    and path.split("/")[-2] == key, "missing name or inconsistent link")
            candidates.append((where, key, dict(model=html.unescape(number), name=label, url=ROOT + path[1:])))
        except ValueError as exc:
            issues.append(f"{where}: {exc}")
    rows = []
    wanted = model_key(model) if model else None
    for where, key, row in candidates:
        if counts[key] > 1:
            issues.append(f"{where}: duplicate model")
        elif not wanted or key == wanted:
            rows.append(row)
    if not rows and issues:
        raise ValueError(f"Cannot verify selection. Skipped {len(issues)}: " + " | ".join(issues))
    if not rows:
        raise InputError(f"{model} absent from {len(blocks)} listed models. Compatibility unknown.")
    return rows, dict(latest_data=None, accessory=code, name=name, total=len(blocks), returned=len(rows),
                      model_filter=model, paginated=False, partial=bool(issues), skipped_count=len(issues), issues=issues,
                      note=NOTE)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.electrolux.com.au"}, timeout=14, max_bytes=2_000_000, expect_json=False)
    target, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != target.scheme or actual.hostname != target.hostname
            or actual.path.removesuffix("/") != target.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("accessory", help="Australian accessory URL or path")
    parser.add_argument("--model", help="Only show this exact appliance model number")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Electrolux Australia", licence="Electrolux Australia. Personal non-commercial use only. Retain all notices.")

    try:
        args = parser.parse_args(argv)
        path = args.accessory.strip().removeprefix(ROOT).removeprefix("/").lower()
        if not re.fullmatch(r"(?:(?:laundry|cooking|fridges-and-freezers|dishwashers)/accessories|"
                            r"air-care/air-care-accessories|vacuum-cleaners/accessories-and-consumables)"
                            r"/[a-z0-9][a-z0-9-]{0,40}/?", path):
            raise InputError("Expected an Australian accessory URL or category/accessories/code/ path")
        if args.model is not None and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", model_key(args.model)):
            raise InputError("Expected an exact appliance model")
        url += path.rstrip("/") + "/"
        page = fetch_page(url)
        rows, info = parse(page, url, args.model)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Electrolux accessory not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Electrolux accessory: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(f"{meta['accessory']} {meta['name']} | {len(rows)} of {meta['total']} listed models")
        if meta["partial"]:
            print(f"Partial list. Skipped {meta['skipped_count']}", *meta["issues"], sep=" | ")
        for row in rows:
            print(row["model"], row["name"], row["url"], sep=" | ")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
