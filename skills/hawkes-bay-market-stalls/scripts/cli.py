#!/usr/bin/env python3
"""Canonical Python CLI for hawkes-bay-market-stalls."""
from __future__ import annotations

import html
import argparse
import re
import unicodedata
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

SOURCE_URL = "https://hawkesbayfarmersmarket.co.nz/hawkes-bay-farmers-market-stallholders/"
PUBLISHER = "Hawke’s Bay Farmers’ Market"
LICENCE = "© Hawke’s Bay Farmers’ Market. No open licence found."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


BASE = "https://hawkesbayfarmersmarket.co.nz/"
URLS = {"hastings": SOURCE_URL, "napier": BASE + "napier-urban-farmers-market-stallholders/"}
CATEGORIES = {
    "baked": "Baked", "beverage": "Beverage", "dairy-eggs": "Dairy & Eggs",
    "food-to-go": "Food to go", "fruit-vegetables": "Fruit & Vegetables",
    "meat-poultry-fish-2": "Meat, Poultry & Fish", "other": "Other", "pantry": "Pantry",
    "specialty": "Specialty",
}


def text(value):
    return " ".join(unescape(re.sub("<[^>]+>", " ", value)).split())


def parse(page, market):
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "Explore more" not in page or
            re.search(r'class="[^"]*(?:pagination|load-more)|\ufffd', page, re.I)):
        raise ValueError("Incomplete or paginated market page")
    empty_page.no_next_page(page)
    canonical = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if canonical != [URLS[market]]:
        raise ValueError("Wrong market directory")
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid directory page timestamp")
    filters = [(key, text(label)) for key, label in re.findall(
        r'<li class="uael-post__header-filter[^>]*data-filter="([^"]+)"[^>]*>(.*?)</li>', page, re.S)]
    if filters != [("*", "All")] + [("." + key, label) for key, label in CATEGORIES.items()]:
        raise ValueError("Changed directory categories")
    cards = re.split(r'<div class="uael-post-wrapper ([^"]+)"[^>]*>', page)
    rows, seen = [], set()
    for classes, card in zip(cards[1::2], cards[2::2]):
        tags = set(classes.split())
        categories = [label for key, label in CATEGORIES.items() if key in tags]
        if (not {"stallholders", market + "-stallholders"} <= tags or not categories
                or tags - CATEGORIES.keys() - {"stallholders", "hastings-stallholders", "napier-stallholders"}):
            raise ValueError("Unknown or missing market or category")
        link, = re.findall(r'<a href="([^"]+)"[^>]*class="uael-post__complete-box-overlay"', card)
        (profile, title), = re.findall(
            r'<h3 class="uael-post__title">\s*<a href="([^"]+)"[^>]*>(.*?)</a>\s*</h3>', card, re.S)
        name = text(title)
        if (not name or link != profile or not re.fullmatch(re.escape(BASE) + r"[a-z0-9-]+/", link)
                or link in seen):
            raise ValueError("Missing or repeated vendor or unexpected profile link")
        rows.append(dict(name=name, categories=categories, profile_url=link))
        seen.add(link)
    if not rows or any(page.count(marker) != len(rows) for marker in (
            'class="uael-post-wrapper', 'class="uael-post__title"', 'class="uael-post__complete-box-overlay"')):
        raise ValueError("Empty or incomplete vendor cards")
    return rows, modified


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("market", choices=URLS)
    parser.add_argument("--name", help="substring of the stallholder name")
    parser.add_argument("--category", choices=[k.removesuffix("-2") for k in CATEGORIES])
    parser.add_argument("--json", action="store_true")
    url = SOURCE_URL
    try:
        args = parser.parse_args(argv)
        url = URLS[args.market]
        name = plain(args.name or "")
        if args.name is not None and not name:
            raise InputError("Supply a stallholder name")
        key = "meat-poultry-fish-2" if args.category == "meat-poultry-fish" else args.category
        page = nzfetch.fetch_text(url, allowed_hosts={"hawkesbayfarmersmarket.co.nz"}, timeout=12, same_page=True)
        items, modified = parse(page, args.market)
        rows = [r for r in items if name in plain(r["name"])
                and (not key or CATEGORIES[key] in r["categories"])]
        if not rows:
            raise InputError("No matching directory card. Attendance and product availability unknown")
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        meta.update(market=args.market, page_modified=modified, listing_date=None, total=len(items),
                    returned=len(rows), paging_complete=True, partial=True,
                    note="Visible directory only. Page timestamp is not a vendor update. "
                         "Listings may be stale. Attendance, stock and full market coverage unknown.")
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({url})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{args.market.title()} | {len(rows)} of {len(items)} directory entries")
        for r in rows:
            print(r["name"], " / ".join(r["categories"]), r["profile_url"], sep=" | ")
        print(meta["note"], "Page modified " + modified, LICENCE, url,
              "Retrieved " + meta["retrieved_at"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
