#!/usr/bin/env python3
"""Read Sal's NZ published pizza prices by name."""
import unicodedata
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

SOURCE = "https://www.sals.co.nz/menu/"
OWNER = "Sal's Authentic New York Pizza"
SIZES = {"slice": "Slice", "half": '14" Pizza', "whole": '18" Pizza'}
PRICE_COUNTS = {"Classic Pizzas": 8, "Legendary Pizzas": 5}
PICTURED = 18
NOTE = ("NZ menu only. The page modification time is not a price effective date. "
        "Branch prices and availability are unverified. Missing price rows mean unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete menu")
    empty_page.no_next_page(page)
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if not stamp.tzinfo or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid menu timestamp")

    gallery, = re.findall(r'<h2>Large 18" New York Pies</h2>(.*?)<h2>SAL’S SPECIALTIES</h2>', page, re.S)
    names = [clean(n) for n in re.findall(r'<h3 class="menu-item__title">(.*?)</h3>', gallery, re.S)]
    if not all(names) or len(names) != PICTURED or len(set(names)) != len(names):
        raise ValueError("Pizza gallery changed or incomplete")

    # The visible key maps the CSS 'half' icon to a 14-inch pizza.
    legend = re.findall(r'class="icon-key icon-key--(\w+)"></div>\s*'
                        r'<div class="icon-key--name">([^<]+)</div>', page)
    if legend != list(SIZES.items()):
        raise ValueError("Menu price key changed")
    prices = {}
    groups = re.findall(r'<div class="menu-list menu-list--pizzas">\s*<h3>(.*?)</h3>'
                        r'(.*?)(?=<div class="menu-list )', page, re.S)
    if ([heading for heading, _ in groups] != list(PRICE_COUNTS)
            or page.count("menu-list--pizzas") != len(groups)):
        raise ValueError("Expected Classic and Legendary price lists")
    for group, section in groups:
        if re.findall(r'class="icon--(\w+)"', section) != list(SIZES):
            raise ValueError("Price column order changed")
        items = re.findall(r'<li class="menu-item">(.*?)</li>', section, re.S)
        if (len(items) != PRICE_COUNTS[group] or section.count('<h4') != len(items)
                or section.count('class="price"') != 3 * len(items)):
            raise ValueError(f"Changed or incomplete {group} prices")
        for item in items:
            title, = re.findall(r'<h4 class="name">(.*?)</h4>', item, re.S)
            name = clean(title)
            values = re.findall(r'<div class="price">([^<]+)</div>', item)
            if ("<li" in item or name not in names or name in prices or len(values) != 3
                    or any(not re.fullmatch(r"[1-9]\d*(?:\.\d{1,2})?", v) for v in values)):
                raise ValueError(f"Unverified name or price in {group}")
            prices[name] = (group, *map(float, values))
    rows = []
    for name in names:
        group, single, small, large = prices.get(name, (None,) * 4)
        rows.append(dict(name=name, category=group, slice_nzd=single, pizza_14_inch_nzd=small,
                         pizza_18_inch_nzd=large, price_listed=name in prices))
    return rows, modified


def fetch():
    return parse(nzfetch.fetch_text(SOURCE, timeout=15, max_bytes=800_000,
                                    allowed_hosts={"www.sals.co.nz"}, same_page=True))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", nargs="?", help="part of a pizza name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.name)
        if args.name is not None and not term:
            raise InputError("Supply a non-empty pizza name")
        menu, modified = fetch()
        rows = [r for r in menu if term in plain(r["name"])]
        if not rows:
            raise InputError("No matching pizza in the NZ menu gallery")
        meta = provenance(SOURCE, OWNER, latest_data=modified)
        meta.update(page_modified=modified, currency="NZD", total=len(rows), pictured=len(menu),
                    priced=sum(r["price_listed"] for r in menu), paging_complete=True, note=NOTE)
        result = result_envelope(rows, meta)
    except InputError as exc:
        result = error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, f"Network error: {exc}", provenance(SOURCE, OWNER),
                                retry_after=exc.retry_after)
    except ValueError as exc:
        result = error_envelope(6, f"Cannot verify pizza menu: {exc}", provenance(SOURCE, OWNER))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        print(f"Sal's NZ — {len(rows)} of {len(menu)} pizzas, {meta['priced']} priced on complete page")
        print(NOTE)
        for row in rows:
            if row["price_listed"]:
                print("{name} ({category}) — NZD slice {slice_nzd:.2f} | 14-inch {pizza_14_inch_nzd:.2f}"
                      " | 18-inch {pizza_18_inch_nzd:.2f}".format(**row))
            else:
                print(row["name"], "— pictured, prices unknown")
        print(SOURCE, "modified", modified, "retrieved", meta["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
