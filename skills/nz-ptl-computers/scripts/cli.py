#!/usr/bin/env python3
"""Read one page of PTL Computers stock, with optional model text filtering."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

from urllib.parse import parse_qs, quote, urlsplit

HOST = "ptlcomputers.co.nz"
BASE = "https://" + HOST + "/e_store/commodity/"
SEARCH = BASE + "search?type="
PRODUCT = BASE + "get_by/e_store_sku/"
TYPES = {"adapter": "Power Adapter", "battery": "Laptop Battery", "dock": "Docking Station",
         "desktop": "Desktop", "laptop": "Laptop", "monitor": "Monitor", "keyboard": "Keyboard"}
SIZE = 20
SKU = re.compile(r"EStore SKU: (SKU-[A-Z0-9]+)\b")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def card(raw):
    text = clean(re.sub(r"<(s|del|strike)\b[^>]*>.*?</\1>", "", raw, flags=re.I | re.S))
    sku, = SKU.findall(text)
    title = re.search(r"<strong>(.*?)</strong>", raw, re.S)
    values = re.findall(r"\$ (\d{1,3}(?:,\d{3})*|\d+)\.(\d{2}) \+GST Stock: (\d+\+?)(?: |$)", text)
    if (len(values) != 1 or not title or not clean(title[1]) or not text.startswith(clean(title[1]) + " $ ")
            or f'href="{PRODUCT}{sku}"' not in raw or text.count("Stock:") != 1
            or text.count("EStore SKU:") != 1):
        raise ValueError("unrecognised stock, ex-GST price or listing")
    dollars, cents, stock = values[0]
    # Keep labelled fields separate. A screen size can differ from the title.
    specs = {}
    for label, value in re.findall(r"<td\b[^>]*>\s*<strong>([^<]+):</strong>(.*?)</td>", raw, re.S):
        if label in ("Processor", "Processor Speed", "Optical Drive", "Screen Size", "Web Cam?") and clean(value):
            specs[label] = clean(value)
    return dict(sku=sku, title=clean(title[1]), stock_label=stock, specifications=specs,
                price_ex_gst=dollars.replace(",", "") + "." + cents, url=PRODUCT + sku)


def parse(page, category, number, model):
    page = re.sub(r"(?is)<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page)
    if "</html>" not in page or not re.search(r"Home " + re.escape(category) + r" (?:--> )*Filter CLEAR", clean(page)):
        raise ValueError("incomplete or unexpected category page")
    (counts,) = re.findall(r"Displaying: (\d+) - (\d+) of (\d+) product\(s\)", clean(page))
    first, last, total = map(int, counts)
    if not total:
        # PTL still advances the range start by 20 on empty pages.
        lists = re.findall(r'<ul style="padding:20px 0;">(.*?)</ul>', page, re.S)
        if ((first, last) != ((number - 1) * SIZE + 1, 0)
                or len(lists) != 1 or lists[0].strip()
                or re.search(r"""class=['"]commodity-list|EStore SKU:|rel\s*=\s*['"]?next|[?&]per_page="""
                             r"|unavailable|unable to load|maintenance", page, re.I)):
            raise ValueError("Inconsistent empty category")
    if last == total and re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b""", page, re.I):
        raise ValueError("Unexpected continuation beyond category total")
    if number > 1 and (number - 1) * SIZE >= total:
        raise InputError(f"Page {number} outside category with {total} listings")
    raw = re.findall('<li class="commodity-list"[^>]*>(.*?)</li>', page, re.S)
    if total and (first != (number - 1) * SIZE + 1 or last != min(total, number * SIZE)
                  or len(raw) != last - first + 1 or len(raw) != page.count('class="commodity-list"')
                  or page.count("EStore SKU:") != sum(item.count("EStore SKU:") for item in raw)):
        raise ValueError("page or listing count mismatch")
    # Count identifiers even on damaged cards. A second price or stock label
    # for the same product cannot be resolved by discarding just that card.
    linked = re.compile(r'href="' + re.escape(PRODUCT) + r'(SKU-[A-Z0-9]+)"')
    counts = Counter()
    for item in raw:
        counts.update(set(SKU.findall(clean(item))) | set(linked.findall(item)))
    rows, skipped = [], []
    for index, item in enumerate(raw, first):
        try:
            row = card(item)
        except ValueError:
            sku = re.search(r"SKU-[A-Z0-9]+", item)
            label = sku[0] if sku else clean(item)[:80] or "unknown product"
            skipped.append(f"listing {index} ({label})")
            continue
        if counts[row["sku"]] > 1:
            skipped.append(f"listing {index} ({row['sku']}, repeated)")
        else:
            rows.append(row)
    term = plain(model)
    matches = [r for r in rows if term in plain(r["title"]) or term == plain(r["sku"])]
    if total and not matches and not skipped:
        raise InputError(f"No matching title or SKU on page {number} only ({first}-{last} of {total})")
    return matches, dict(category=category, model=model or None, page=number, first=first, last=last,
                         partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                         category_total=total, returned=len(matches), next_page=number + 1 if last < total else None,
                         paging_complete=last == total and number == 1, updated_at=None,
                         currency_symbol="$", tax_label="+GST",
                         note="Undated. Title or exact SKU matches on this page only. Prices exclude GST. Stock labels can change."
                         if total else "No products listed in this category. Stock unknown.")


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc, parts.path.removesuffix("/"),
            parse_qs(parts.query, keep_blank_values=True, errors="strict"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=TYPES)
    parser.add_argument("--model", help="Title substring or full EStore SKU on this page")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = SEARCH + "Laptop"

    def meta():
        return provenance(url, "PTL Computers", licence="Copyright PTL Computers Ltd. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        if args.page < 1 or (args.model is not None and not plain(args.model)):
            raise InputError("Use a positive page number and non-empty model text")
        category = TYPES[args.category]
        url = SEARCH + quote(category) + (f"&per_page={args.page}" if args.page > 1 else "")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
        if request_key(final) != request_key(url):
            raise ValueError("Redirect changed the requested page or query")
        page = raw.decode("utf-8")
        rows, info = parse(page, category, args.page, (args.model or "").strip())
        details = dict(meta(), **info)
        if not rows and info["skipped"]:
            return error_envelope(6, "Cannot verify matches on an incomplete PTL page.", details)
        return result_envelope(rows, details)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify PTL category ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["category"], info["returned"], "matches within", info["first"], "-", info["last"],
              "of", info["category_total"], "• next page", info["next_page"] or "none")
        print(info["note"])
        for row in data["results"]:
            print(row["title"], "• $" + row["price_ex_gst"], "+GST • Stock:", row["stock_label"])
            if row["specifications"]:
                print(" ", " • ".join(f"{k}: {v}" for k, v in row["specifications"].items()))
            print(" ", row["sku"], row["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    if "--json" not in argv and data["meta"].get("skipped"):
        print("Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
