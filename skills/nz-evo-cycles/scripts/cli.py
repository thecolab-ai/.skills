#!/usr/bin/env python3
"""Read Evo Cycles NZ store stock indicators by product variation."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.evocycles.co.nz"
BASE = "https://" + HOST
PRODUCT = re.compile(r"/Product/([1-9][0-9]{0,9})/([a-z0-9][a-z0-9-]{0,240})")
STOCK = {("text-success fa fa-check", ""): "In stock",
         ("text-danger fa fa-times", ""): "Out of stock",
         ("text-warning", "Low Stock"): "Low Stock"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=12, max_bytes=5_000_000)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return data.decode("utf-8-sig")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def usable_label(value):
    if not isinstance(value, str) or re.search(r"[\ud800-\udfff\ufffd]", value):
        return False
    return any(c.isprintable() and not c.isspace() for c in value)


def required(item, field):
    value = item.get(field) if isinstance(item, dict) else None
    if not usable_label(value):
        raise ValueError("missing " + field)
    return value.strip()


def stock_block(text):
    # Accessories go straight from this table to other sections of the page.
    depth = 1
    for tag in re.finditer(r"</?div\b[^>]*>", text):
        depth += -1 if tag[0].startswith("</") else 1
        if not depth:
            return text[:tag.end()]
    raise ValueError("unclosed stock table")


def stores(block, code, skipped):
    rows = {}
    row_marker = '<div class="row border-bottom m-0">'
    head, *parts = block.split(row_marker)
    if not parts or head.strip():
        raise ValueError("changed store table")
    seen = set()
    for i, part in enumerate(parts):
        cell = re.fullmatch(
            r'\s*<div class="col-8">\s*<(a|p)\b[^>]*>([^<>]+)</\1>\s*</div>\s*'
            r'<div class="col-4">\s*<p class="m-0 text-center">\s*'
            r'<span class="([^"]+)">([^<>]*)</span>\s*</p>\s*</div>\s*</div>\s*'
            + (r'</div>\s*' if i == len(parts) - 1 else ""), part)
        label = re.search(r'<div class="col-8">\s*<(?:a|p)\b[^>]*>([^<>]+)</(?:a|p)>', part)
        place = html.unescape(label[1]).strip() if label else ""
        if not usable_label(place):
            place = ""
        state = STOCK.get((cell[3].strip(), cell[4].strip())) if cell else None
        if not place or place in seen or not state:
            skipped.append(f"{code} row {i+1} ({place or 'unknown store'})")
            if place in rows:
                del rows[place]
                skipped.append(f"{code} earlier entry ({place})")
        else:
            rows[place] = state
        if place:
            seen.add(place)
    return rows, seen


def parse(page, path):
    number, slug = PRODUCT.fullmatch(path).groups()
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    marker = "variations: ["
    if "</html>" not in page or page.count(marker) != 1:
        raise ValueError("missing or incomplete product")
    graph, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    products = [r for r in json.loads(graph)["@graph"] if r["@type"] == "Product"]
    product, = products
    if product["url"] != slug or str(product["productID"]) != number:
        raise ValueError("wrong product returned")
    title = required(product, "name")
    options, _ = json.JSONDecoder().raw_decode("[" + page.split(marker)[1])
    notice = None
    if '<p id="avalibility-text"' in page:
        note, = re.findall(r'<p id="avalibility-text"[^>]*>([^<]+)</p>', page)
        notice = html.unescape(note).strip() or None
    blocks = page.split('<div class="stock-holding"')[1:]
    skipped = []
    location_sets = {}
    tables = {}
    for block in blocks:
        match = re.match(r""" v-if="selected\?\.id == '(\d+)'">""", block)
        if not match or match[1] in tables:
            raise ValueError("missing or repeated variation code")
        key = match[1]
        tables[key], names = stores(stock_block(block[match.end():]), key, skipped)
        location_sets[key] = names
    if not isinstance(options, list) or not options or len(tables) != len(options):
        raise ValueError("missing variations or stock tables")
    locations = set().union(*location_sets.values())
    if not skipped and ("Logistics Centre" not in locations or len(locations) < 2):
        raise ValueError("missing showroom or logistics centre")
    rows = []
    gaps = []
    for option in options:
        key = str(option["id"])
        table = tables.pop(key, None)
        if table is None:
            raise ValueError("unknown variation")
        for missing in sorted(locations - location_sets[key]):
            gaps.append(f"{key} ({missing})")
        # A known code with no usable label invalidates only this size/colour.
        # Bad store rows in that table are already counted by stores().
        try:
            name = required(option, "name")
        except ValueError:
            skipped.extend(f"{key} ({place}, missing variation name)" for place in table)
            continue
        for place, state in table.items():
            rows.append(dict(variation=name, code=key, location=place, stock=state,
                             logistics_centre=place == "Logistics Centre"))
    if not rows:
        raise ValueError("no verified stock rows")
    return rows, dict(product=title, variations=len(options), locations=len(locations),
                      warehouse_notice=notice, partial=bool(skipped or gaps), skipped=skipped,
                      missing_locations=gaps,
                      skipped_count=len(skipped))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="full Evo Cycles NZ /Product/ URL")
    parser.add_argument("--store", help="substring of location name")
    parser.add_argument("--code", help="exact variation code from a previous result")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Evo Cycles", licence="Evo Cycles policies apply. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        path = args.product.removeprefix(BASE).removesuffix("/")
        if not args.product.startswith(BASE) or not PRODUCT.fullmatch(path):
            raise InputError("Supply the direct Evo Cycles NZ /Product/ URL without parameters")
        place = plain(args.store) if args.store is not None else ""
        if (args.store is not None and not place) or (args.code is not None and not args.code.isdigit()):
            raise InputError("Use a location name or numeric variation code")
        url = BASE + path
        page = read_source(url)
        rows, detail = parse(page, path)
        matches = [r for r in rows if place in plain(r["location"])
                   and (args.code is None or r["code"] == args.code)]
        if not matches and detail["partial"]:
            raise ValueError("no verified match in partial stock tables")
        if not matches:
            raise InputError("No matching location or variation. Omit filters to see available labels.")
        info = dict(meta(), **detail, total=len(rows) + detail["skipped_count"], returned=len(matches), paging_complete=True,
                    updated_at=None, note="Undated stock indicators. Warehouse stock does not imply showroom stock or pickup.")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Could not verify Evo Cycles stock tables ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['product']} • {info['returned']} of {info['total']} variation/location pairs")
        print(info["note"])
        if info["warehouse_notice"]:
            print(info["warehouse_notice"])
        if info["missing_locations"]:
            print("Partial. Locations absent from a variation", *info["missing_locations"])
        if info["skipped"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        for row in data["results"]:
            print(row["code"], row["variation"], "•", row["location"], "•", row["stock"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
