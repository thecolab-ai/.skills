#!/usr/bin/env python3
"""Read Tiaki Wai's current residential water restriction cards."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.tiakiwai.co.nz/water-networks/topic/drinking-water/water-conservation/water-restrictions"
LICENCE = "© Tiaki Wai. Personal, informational or non-commercial use. Commercial use requires permission."
CITIES = {
    "Porirua City Council": "Porirua",
    "Upper Hutt City Council": "Upper Hutt",
    "Hutt City Council": "Lower Hutt",
    "Wellington City Council": "Wellington",
}
NOTE = "Current as displayed. Tiaki Wai gives no update date for these cards. Freshness unknown."
PREFIX = "e-water-restrictions__"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    text = re.sub(r"<br\s*/?>", " ", text)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def single(pattern, text, field):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f"Missing or ambiguous {field} in water restrictions")
    return matches[0]


def parse(page):
    # The key and the explanatory panels list *all* levels. Only council cards
    # tell us which one applies. Restrict parsing to the current widget.
    start = f'<h2 class="{PREFIX}title">Current water restrictions</h2>'
    end = f'<div class="{PREFIX}detail-modal-backdrop">'
    if page.count(start) != 1 or page.count(end) != 1 or re.search(r'rel=["\']next', page):
        raise ValueError("Expected one complete current water restrictions widget")
    widget, marker, _ = page.split(start)[1].partition(end)
    if not marker:
        raise ValueError("Incomplete restrictions widget")
    cards, marker, panels = widget.partition(f'<div class="{PREFIX}detail-modal">')
    if not marker:
        raise ValueError("Missing restriction details")
    rules = {}
    for panel in panels.split(f'<div class="{PREFIX}detail-modal-content ')[1:]:
        level = single(r'^e-water-restrictions__detail-modal-content--level-([1-4])">', panel, "rule level")
        body = single(r'<div class="e-water-restrictions__detail-modal-content-text">(.*?)</div>', panel, "rules")
        paragraphs = [clean(p) for p in re.findall(r"<p>(.*?)</p>", body, re.S)]
        minimum = {"1": 3, "2": 2, "3": 4, "4": 3}
        if (level in rules or len(paragraphs) < minimum[level] or not all(paragraphs)
                or re.sub(r"<p>.*?</p>", "", body, flags=re.S).strip()
                or body.count("<p>") != len(paragraphs)):
            raise ValueError("Duplicate or incomplete water restriction text")
        rules[level] = paragraphs

    rows = []
    for card in cards.split(f'<div class="{PREFIX}area">')[1:]:
        council = clean(single(r'<h3 class="e-water-restrictions__area-title">(.*?)</h3>', card, "council"))
        level = single(r'<div class="e-water-restrictions__level-graphic e-water-restrictions__level--([0-4])(?=[ "])', card, "level")
        summary = clean(single(r'<div class="e-water-restrictions__level-content">([^<]*)<', card, "summary"))
        links = re.findall(r'e-water-restrictions__trigger-modal e-water-restrictions__level--(\d+)', card)
        if not summary or council not in CITIES or links != ([] if level == "0" else [level]):
            raise ValueError("Unknown council, empty card or conflicting water restriction level")
        if level != "0" and level not in rules:
            raise ValueError("Missing published rules for the displayed restriction level")
        rows.append({"council": council, "city": CITIES[council], "level": int(level),
                     "summary": summary, "rules": rules.get(level)})
    if len(rows) != len(CITIES) or {r["council"] for r in rows} != CITIES.keys():
        raise ValueError("Expected one card per metropolitan Wellington council")
    return rows


def lookup(city):
    if city is not None:
        city = " ".join(city.split()).casefold()
        if city not in {name.casefold() for name in CITIES.values()}:
            raise InputError("Choose one of " + ", ".join(CITIES.values()))
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.tiakiwai.co.nz"}, timeout=10, max_bytes=600_000)
    rows = parse(page)
    selected = [r for r in rows if city is None or r["city"].casefold() == city]
    meta = provenance(URL, "Tiaki Wai", licence=LICENCE)
    meta.update(total_councils=len(rows), returned=len(selected), paging_complete=True,
                time_zone="Pacific/Auckland", source_date=None, note=NOTE)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(required=True).add_parser("current", help="current levels and rules")
    cmd.add_argument("--city", help=", ".join(CITIES.values()))
    cmd.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.city)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        if "--json" in argv:
            meta = provenance(URL, "Tiaki Wai", licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(f"{LICENCE}\n{URL}\nRetrieved {meta['retrieved_at']} | {NOTE}")
        print(f"{meta['returned']}/{meta['total_councils']} councils | complete page | Pacific/Auckland")
        for row in data["results"]:
            print(f"\n{row['city']} ({row['council']}) | Level {row['level']} | {row['summary']}")
            print("\n".join(row["rules"] or ["No detail panel for this level."]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
