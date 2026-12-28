#!/usr/bin/env python3
"""Read the default Boost Juice Australia menu by section or product."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.boostjuice.com.au"
URL = "https://" + HOST + "/order"
OWNER = "Boost Juice Bars"
NOTE = ("Undated default menu. Choose a store for local prices and availability. "
        "See Boost product notes for ^ caffeine and † supplement warnings.")
TERMS = "Personal non-commercial use only. https://www.boostjuice.com.au/legal/terms"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if isinstance(value, str) and "\ufffd" not in value:
        return " ".join(value.split()) or None
    return None


def size_code(value):
    term = plain(value)
    return {"original": "orig", "medium": "med", "small": "sml"}.get(term, term)


def menu(page):
    if re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&]page=\d""", page, re.I):
        raise ValueError("Unexpected menu pagination")
    if "</html>" not in page or "Choose a store for prices & availability" not in html.unescape(page):
        raise ValueError("Incomplete page or missing default store prompt")
    tabs = [label(html.unescape(re.sub("<[^>]+>", "", body))) for body in
            re.findall(r'<button [^>]*role="tab"[^>]*>(.*?)</button>', page, re.S)]
    chunks = re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', page, re.S)
    payload = "".join(json.loads(chunk) for chunk in chunks)
    marker = '"content":{"categories":'
    if payload.count(marker) != 1:
        raise ValueError("Expected one public menu")
    data, _ = json.JSONDecoder().raw_decode(payload, payload.index(marker) + len('"content":'))
    if (data["__typename"] != "MenuContent" or not isinstance(data["categories"], list)
            or not tabs or None in tabs or len(set(tabs)) != len(tabs)
            or tabs != [label(c["displayName"]) for c in data["categories"]]):
        raise ValueError("Cannot verify menu categories")
    return data


def valid_id(key):
    return isinstance(key, str) and key.isascii() and key.isdigit()


def index(items, kind):
    if not isinstance(items, list):
        raise ValueError(f"Missing {kind} list")
    result = {}
    for item in items:
        if isinstance(item, dict) and valid_id(key := item.get("id")):
            result[key] = item if key not in result and item.get("__typename") == kind else None
    return result


def variant(item):
    if not item or not (name := label(item.get("displayName"))):
        return None
    cents = item.get("price")
    energy = item.get("energy")
    match = re.fullmatch(r"([0-9]{1,6}) KJ", energy) if isinstance(energy, str) else None
    try:
        price = cents / 100 if type(cents) is int and cents > 0 else None
    except OverflowError:
        price = None
    return dict(variant=name, price_aud=price,
                energy_kj=int(match[1]) if match else None)


def records(data):
    products = index(data["products"], "Product")
    variants = index(data["variations"], "Variation")
    rows, skipped, total = [], [], 0
    for cat in data["categories"]:
        section = label(cat["displayName"])
        keys = cat["productIds"]
        if (cat["__typename"] != "Category" or cat["bundleIds"] != [] or cat["displayAsBundles"] is not False
                or not isinstance(keys, list)):
            raise ValueError(f"Cannot verify product listing for {section}")
        total += len(keys)
        counts = Counter(k for k in keys if valid_id(k))
        for pos, key in enumerate(keys, 1):
            product = products.get(key) if valid_id(key) and counts[key] == 1 else None
            name = label(product.get("displayName")) if product else None
            ids = product.get("variationIds") if product else None
            if not name or not isinstance(ids, list) or not ids:
                skipped.append(f"{section} item {pos} ({name or key})")
                continue
            sizes = Counter(k for k in ids if valid_id(k))
            for n, vid in enumerate(ids, 1):
                item = variant(variants.get(vid)) if valid_id(vid) and sizes[vid] == 1 else None
                if not item:
                    skipped.append(f"{section} / {name} variant {n} ({vid})")
                    continue
                rows.append(dict(section=section, name=name, description=label(product.get("description")), **item))
    if not rows:
        raise ValueError("No verifiable menu entries")
    return rows, skipped, total


def fetch_text():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=20, max_bytes=3000000)
    if final.split("#", 1)[0].removesuffix("/") != URL:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Part of a drink or snack name")
    parser.add_argument("--section", help="Exact menu section")
    parser.add_argument("--size", choices=("orig", "med", "sml"), type=size_code,
                        help="Orig (original), Med (medium) or Sml (small)")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=TERMS)

    try:
        args = parser.parse_args(argv)
        if not (args.name or args.section) or any(v is not None and not plain(label(v)) for v in (args.name, args.section)):
            raise Invalid("Supply non-blank --name or --section")
        page = fetch_text()
        data = menu(page)
        sections = [label(c["displayName"]) for c in data["categories"]]
        section = plain(label(args.section))
        if section and section not in [plain(s) for s in sections]:
            raise Invalid("Unknown section. Choose from " + ", ".join(sections))
        term = plain(label(args.name))
        rows, skipped, total = records(data)
        selected = [r for r in rows if term in plain(r["name"])
                    and (not section or section == plain(r["section"]))
                    and (not args.size or args.size == plain(r["variant"].split()[0]))]
        info = meta()
        unknown = any(r["price_aud"] is None or r["energy_kj"] is None for r in selected)
        info.update(total_listings=total, verified_variants=len(rows), returned=len(selected), paging_complete=True,
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped or unknown),
                    menu_date=None, note=NOTE)
        empty = [name for name, cat in zip(sections, data["categories"]) if not cat["productIds"]]
        if empty:
            if re.search(r"unavailable|unable to load", page, re.I):
                raise ValueError("Incomplete menu")
            info["note"] += " Unverified sections with no product IDs: " + ", ".join(empty) + "."
            info["partial"] = True
            if section in [plain(s) for s in empty]:
                raise ValueError("No verifiable products in the requested section")
        if not selected:
            if skipped or empty:
                return error_envelope(6, "No verified match in partial menu", info)
            return error_envelope(2, "No matching menu item or size", info)
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify Boost menu: {exc}", meta())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], TERMS)
        print(m["note"])
        print(m["returned"], "of", m["verified_variants"], "verified variants from",
              m["total_listings"], "listings. One page.")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        previous = None
        for r in data["results"]:
            price = "price unknown" if r["price_aud"] is None else f"AUD {r['price_aud']:.2f}"
            energy = "energy unknown" if r["energy_kj"] is None else f"{r['energy_kj']} kJ"
            print(r["section"], r["name"], r["variant"], price, energy, sep=" | ")
            product = (r["section"], r["name"], r["description"])
            if r["description"] and previous != product:
                print("Product description |", r["description"])
            previous = product
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
