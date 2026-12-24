#!/usr/bin/env python3
"""Find New Zealand Bakels Supreme Pie Awards placements, 2024–2026."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

BASE = "https://pieawards.nz/winners/pie-awards/"
OWNER = "Bakels New Zealand"
CATEGORIES = ("Bacon & Egg", "Mince & Gravy", "Mince & Cheese", "Potato Top",
              "Steak & Gravy", "Steak & Cheese", "Chicken & Vegetables",
              "Gourmet Meat", "Vegetarian", "Café Boutique", "Commercial/Wholesale")
DESCRIBED = {"Gourmet Meat", "Vegetarian", "Café Boutique"}
PLACES = {"gold": "Gold Award", "silver": "Silver Award", "bronze": "Bronze Award",
          "commended": "Highly Commended", **{f"{n}th": f"{n}th" for n in range(5, 11)}}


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


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def fold(text):
    return " ".join(plain(text).replace("&", " and ").split())


def parse(page, year):
    title = f"{year} New Zealand Bakels Supreme Pie Awards Winner"
    if ("\ufffd" in page or "</html>" not in page
            or f'<h1 class="winner-card-title">{title}</h1>' not in page
            or f"<h2>{title}s by Category</h2>" not in page):
        raise ValueError(f"Missing or incomplete {year} awards page")
    empty_page.no_next_page(page)

    def winner(field):
        values = re.findall(f'<div class="winner-card-{field}">(.*?)</div>', page, re.S)
        if len(values) != 1 or not clean(values[0]):
            raise ValueError("Missing or ambiguous Supreme winner")
        return clean(values[0])

    supreme = (winner("category"), winner("address"))
    sections = re.split(r"<h4>(.*?)</h4>", page, flags=re.S)
    if (tuple(map(clean, sections[1::2])) != CATEGORIES
            or page.count("<table") != len(CATEGORIES)):
        raise ValueError("Unexpected category list or table count")
    entries = []
    for category, section in zip(CATEGORIES, sections[2::2]):
        tables = re.findall(r'<table class="results-table">(.*?)</table>', section, re.S)
        if len(tables) != 1:
            raise ValueError(f"Missing results table for {category}")
        rows = re.findall(r"<tr>(.*?)</tr>", tables[0], re.S)
        places = list(PLACES.values())[:4 if category == "Commercial/Wholesale" else 10]
        if (len(rows) != len(places) + 1 or tables[0].count("<tr") != len(rows)
                or re.findall(r"<th>(.*?)</th>", rows[0], re.S) !=
                ["Place", "Baker", "Bakery", "Address / Description"]):
            raise ValueError(f"Changed header or incomplete table for {category}")
        for expected, row in zip(places, rows[1:]):
            cells = list(map(clean, re.findall(r"<td>(.*?)</td>", row, re.S)))
            if len(cells) != 4 or cells[0] != expected or not cells[2]:
                raise ValueError(f"Missing or changed {category} {expected} result")
            place, _, bakery, detail = cells
            address, bullet, pie = map(str.strip, detail.partition("•"))
            if not address or (category in DESCRIBED and not pie) or (bullet and not pie):
                raise ValueError(f"Incomplete address or description for {category} {place}")
            entries.append(dict(category=category, place=place, bakery=bakery, address=address,
                                description=pie or None, supreme=place == "Gold Award"
                                and (category, bakery) == supreme))
    if sum(r["supreme"] for r in entries) != 1:
        raise ValueError("Supreme winner does not match a category gold entry")
    return entries


def fetch(year):
    page = nzfetch.fetch_text(BASE + year, timeout=15, max_bytes=500_000,
                              allowed_hosts={"pieawards.nz"}, same_page=True)
    return parse(page, year)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", choices=["2024", "2025", "2026"], default="2026")
    parser.add_argument("--place", type=str.lower, choices=["supreme", *PLACES])
    parser.add_argument("--category", type=fold, help="part of a category name")
    parser.add_argument("--search", type=fold, help="part of a bakery, address or description")
    parser.add_argument("--json", action="store_true")
    url = BASE + "2026"
    try:
        args = parser.parse_args(argv)
        url = BASE + args.year
        if args.search == "" or args.category == "":
            raise InputError("Supply a non-empty search or category")
        entries = fetch(args.year)
        rows = [r for r in entries
                if (not args.category or args.category in fold(r["category"]))
                and (not args.search or any(args.search in fold(r[k] or "")
                                            for k in ("bakery", "address", "description")))
                and (not args.place or (r["supreme"] if args.place == "supreme"
                                        else r["place"] == PLACES[args.place]))]
        if not rows:
            raise InputError(f"No matching placements in {args.year}")
        meta = provenance(url, OWNER, licence="Copyright Bakels New Zealand", latest_data=args.year)
        meta.update(total=len(rows), placement_count=len(entries), paging_complete=True)
        result = result_envelope(rows, meta)
    except InputError as exc:
        result = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", provenance(url, OWNER),
                                retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", provenance(url, OWNER))
    except ValueError as exc:
        result = error_envelope(6, str(exc), provenance(url, OWNER))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"NZ Bakels Pie Awards {args.year} — {len(rows)} of {len(entries)} placements (complete page)")
        for r in rows:
            place = r["place"] + (" (Supreme winner)" if r["supreme"] else "")
            print(place, r["category"], r["bakery"], r["address"],
                  r["description"] or "no description listed", sep=" — ")
        print(url, "retrieved", meta["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
