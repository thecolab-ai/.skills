#!/usr/bin/env python3
"""Read St Pierre's Sushi NZ menu and weekday value offers."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOME = "https://stpierres.co.nz/"
MENU = HOME + "menu"
OWNER = "St Pierre's Sushi"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
WARNING = ("Undated NZ menu. Regular prices and branch availability unknown. "
           "Site Today markers can disagree. Use weekday labels only.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def page(url):
    data = nzfetch.fetch_text(url, allowed_hosts={"stpierres.co.nz"}, timeout=10, max_bytes=2_000_000)
    if "</html>" not in data or "\ufffd" in data or re.search(r'rel="next"|>Load more<', data, re.I):
        raise ValueError("Incomplete or paged menu")
    return re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", data, flags=re.S | re.I)


def menu(data):
    # A missed heading would silently put all its cards under the previous category.
    nav = [clean(label) for label in re.findall(r'<a class="current">([^<]+)</a>', data)]
    sections = re.split(r"<h2\b[^>]*>([^<]+)</h2>", data)
    if not nav or [clean(label) for label in sections[1::2]] != nav:
        raise ValueError("Menu category headings disagree with navigation")
    if len(sections) < 3 or 'alt="Value of The Day"' not in sections[0]:
        raise ValueError("Menu categories or value section missing")
    rows = []
    links = set()
    for i in range(0, len(sections), 2):
        category = clean(sections[i-1]) if i else "Sushi Value of the Day"
        cards = re.findall(r'<article class="product">(.*?)</article>', sections[i], re.S)
        if not i and cards and 'alt="Value of The Day"' in cards[0] and "<a " not in cards[0]:
            cards.pop(0)
        if not category or not cards:
            raise ValueError("Missing or empty category")
        for card in cards:
            path = re.findall(r'href="(/menu-detail/[a-z0-9-]+)"', card)
            name = re.findall(r"<h3>([^<]+)</h3>", card)
            size = re.findall(r'<p class="price"><span>([^<]*)</span></p>', card)
            days = re.findall(r'<p class="weekday">([^<]+)</p>', card)
            if (len(path) != 1 or path[0] in links or len(name) != 1 or not clean(name[0])
                    or len(size) != 1 or len(days) != (1 if i == 0 else 0)):
                raise ValueError("Changed menu card or duplicate link")
            links.add(path[0])
            rows.append(dict(name=clean(name[0]), category=category, url=HOME.rstrip("/") + path[0],
                             weekday=days[0] if days else None, size=clean(size[0]) or None,
                             price_nzd=None))
    if (len(rows) != data.count('href="/menu-detail/') or data.count("<article") != len(rows)+1
            or sorted(r["weekday"] for r in rows if r["weekday"]) != sorted(DAYS)):
        raise ValueError("Incomplete menu or weekday rotation")
    return rows


def add_offers(rows, data):
    prices = re.findall(r'<section class="sushi-price(?: mobile)?">(.*?)</section>', data, re.S)
    values = []
    for block in prices:
        amount = re.findall(r"<h2>(?:<sup>\$</sup>)?([1-9]\d*\.\d{2})</h2>", block)
        pieces = re.findall(r"<span>([1-9]\d* PIECES)</span>", block)
        if len(amount) != 1 or len(pieces) != 1 or "<sup>$</sup>" not in block:
            raise ValueError("Unknown value price or piece count")
        values.append((amount[0], pieces[0]))
    if len(values) != 2 or len(set(values)) != 1:
        raise ValueError("Homepage price displays missing or inconsistent")
    pairs = re.findall(r'<h5\b[^>]*>([^<]+)</h5>\s*<p class="sushi-name"[^>]*>([^<]*)</p>', data)
    if {(day, clean(name)) for day, name in pairs} != {(r["weekday"], r["name"]) for r in rows if r["weekday"]}:
        raise ValueError("Homepage and menu weekday offers disagree")
    for row in rows:
        if row["weekday"]:
            if row["size"] is not None:
                raise ValueError("Value item size now listed separately on menu")
            row["price_nzd"], row["size"] = values[0]
            row["price_source"] = HOME


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="item or category substring")
    parser.add_argument("--day", choices=DAYS, type=str.title, help="only that weekday's value offer")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(MENU, OWNER, licence="All rights reserved")

    try:
        args = parser.parse_args(argv)
        term = args.search.strip().casefold() if args.search is not None else ""
        if args.search is not None and not term:
            raise InputError("Supply a non-empty search")
        rows = menu(page(MENU))
        matches = [r for r in rows if (not args.day or args.day == r["weekday"])
                   and (term in r["name"].casefold() or term in r["category"].casefold())]
        if not matches:
            raise InputError("No matching item in the published menu")
        if any(r["weekday"] for r in matches):
            add_offers(rows, page(HOME))
        result = result_envelope(matches, dict(meta(), total=len(matches), menu_count=len(rows),
                                              paging_complete=True, update_date=None,
                                              time_zone="Pacific/Auckland", warning=WARNING))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, str(exc), meta())
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], MENU, file=sys.stderr)
    else:
        print(f"{len(matches)} of {len(rows)} menu entries (complete page, Pacific/Auckland)")
        for r in matches:
            label = r["category"] + (" — " + r["weekday"] if r["weekday"] else "")
            print(f"{label} — {r['name']} — {r['size'] or 'size unknown'} — {r['url']}")
            if r["weekday"]:
                print("Value offer NZD", r["price_nzd"], HOME)
        print(WARNING)
        print(MENU, "retrieved", result["meta"]["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
