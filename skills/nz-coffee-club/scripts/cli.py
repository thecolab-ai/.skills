#!/usr/bin/env python3
"""Read one section of The Coffee Club New Zealand desktop menu."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "thecoffeeclub.co.nz"
BASE = "https://" + HOST + "/menu/"
OWNER = "The Coffee Club New Zealand"
LICENCE = "© The Coffee Club New Zealand. All rights reserved."
SECTIONS = ("all-day-breakfast", "classics", "burgers", "sandwiches", "tacos-nachos",
            "fresh-salads", "kids-meal", "hot-beverages", "cold-beverages")
UNPRICED = {"kids-meal", "hot-beverages", "cold-beverages"}
NOTE = ("Desktop menu only. Mobile names and items may differ. NZD inferred from the NZ site. "
        "Null price means unlisted. Page modification date only. Current café prices and availability unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fold_and(words):
    return " ".join(re.sub(r"\band\b", "&", words).replace("&", " & ").split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=2000000, allowed_hosts=[HOST])
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected menu redirect")
    return data.decode("utf-8-sig")


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def cards(page):
    # Food columns alternate between photos and text. Beverage columns
    # contain their own images. Never pair widgets from adjacent columns.
    blocks = re.split(r"(?=<section\b)", page)
    for block in blocks:
        opening, _, body = block.partition(">")
        if "elementor-top-section" not in opening or "elementor-hidden-mobile" not in opening:
            continue
        body, close, _ = body.partition("</section>")
        columns = re.split(r'<div\b[^>]*\belementor-top-column\b[^>]*>', body)[1:]
        if len(columns) != 4:
            if "elementor-widget-text-editor" in body or "$" in clean(body):
                raise ValueError("Changed desktop menu grid")
            continue
        if not close:
            raise ValueError("Truncated menu section")
        for column in columns:
            if "elementor-widget-text-editor" in column or clean(column):
                yield column


def fields(column):
    widgets = re.findall(r'data-widget_type="text-editor\.default"[^>]*>\s*'
                         r'<div class="elementor-widget-container">(.*?)</div>', column, re.S)
    values = [clean(w) for w in widgets]
    if values and values[0] == "NEW":
        values.pop(0)
    return values


def parse(page, section, url):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if ("</html>" not in page or canonical.removesuffix("/") != url.removesuffix("/")
            or re.search(r'rel=["\']next|/page/\d+/', page, re.I)):
        raise ValueError("Wrong, paginated or incomplete menu")
    raw, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if stamp.utcoffset() is None or stamp > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("Unverified page modification time")
    rows, skipped = [], []
    for pos, column in enumerate(cards(page), 1):
        values = fields(column)
        name = values[0] if values and "$" not in values[0] else None
        price = None
        valid = bool(name) and not re.search(r"<(?:del|s|strike|sup)\b|line-through|\ufffd", column, re.I)
        if section in UNPRICED:
            valid = valid and len(values) == 1 and "$" not in clean(column)
        else:
            amount = re.fullmatch(r"\$\s*(\d+(?:\.\d{2})?)", values[1]) if len(values) in (2, 3) else None
            if amount and clean(column).count("$") == 1 and not re.fullmatch(r"0+(?:\.00)?", amount[1]):
                price = amount[1]
            else:
                valid = False
        if not valid:
            skipped.append(dict(position=pos, name=name))
            continue
        row = dict(name=name, price_nzd=price)
        if len(values) == 3 and values[2]:
            row["description"] = values[2]
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable menu items")
    return stamp, rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=SECTIONS)
    parser.add_argument("--search", help="Case-insensitive item name fragment within this section")
    parser.add_argument("--include-description", action="store_true", help="Also search the written menu descriptions")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Empty search term")
        folded = fold_and(term)

        def matches(value):
            words = plain(value)
            return term in words or folded in fold_and(words)

        url += args.section + "/"
        stamp, items, skipped = parse(fetch(url), args.section, url)
        rows = [r for r in items if matches(r["name"])
                or (args.include_description and matches(r.get("description")))]
        if not rows:
            if skipped:
                raise ValueError(f"No verified match on incomplete menu. Skipped {skipped}")
            raise Invalid("No matching desktop menu item in this section")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
        meta.update(section=args.section, currency="NZD", note=NOTE, search=args.search,
                    possibly_stale=datetime.now(timezone.utc) - stamp > timedelta(days=90),
                    section_total=len(items) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Could not verify menu: {exc}", None
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(NOTE)
        if m["possibly_stale"]:
            print("Possibly stale. Page over 90 days old.")
        print(m["returned"], "shown of", m["section_total"], "on the desktop menu in this section")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in doc["results"]:
            print(row["name"], "NZD " + row["price_nzd"] if row["price_nzd"] else "price unknown", sep=" | ")
            if "description" in row:
                print("  ", row["description"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
