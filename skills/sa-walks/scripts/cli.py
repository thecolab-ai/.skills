#!/usr/bin/env python3
"""Read Walking SA's South Australian walk cards."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

OWNER = "Walking SA"
BASE = "https://www.walkingsa.org.au/walk/"
URL = BASE + "find-a-place-to-walk-view-all/"
CREDIT = "© Walking SA. No open licence identified."
NOTE = ("Partial directory. Card dates and current conditions unknown. Tags alone do not "
        "confirm access, permission, suitability or the absence of restrictions.")
MINIMUM = 738
TAGS = ("dog-friendly", "wheelchair-accessible", "child-friendly", "pram-friendly",
        "get-to-by-public-transport", "toilets", "drinking-water", "campsites-on-trail",
        "easy", "moderate", "challenging", "circuit", "return", "one-way",
        "up-to-2-hours", "half-day", "full-day", "multiple-days")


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


def walk(card):
    (key, classes), = re.findall(r'<li id="find-a-walk_(\d+)" class="filterme find-a-walk ([^"]+)"', card)
    link, = re.findall(r'<a href="([^"]+)"', card)
    title, = re.findall(r'<h2>([^<]+)</h2>', card)

    def field(name):
        value, = re.findall(r' data-' + name + '="([^"]*)"', card)
        return " ".join(unescape(value).split()) or None

    length = field("walklength")
    if (field("walkid") != key or not title.strip()
            or not re.fullmatch(re.escape(BASE) + r"find-a-place-to-walk/[a-z0-9-]+/", link)
            or (length and not re.fullmatch(r"(?:[0-9]*\.)?[0-9]+", length))):
        raise ValueError("Invalid walk ID, title, URL or distance")
    times = re.findall(r'class="key_info_item walk_time_decimal"><div [^>]+>([^<]+)</div>', card)
    if len(times) != card.count('class="key_info_item walk_time_decimal"') or len(times) > 1:
        raise ValueError("Unexpected card time")
    return dict(name=unescape(title).strip(), region=field("region"), park=field("parkname"),
                trail=field("trail"), distance_km=float(length) if length else None,
                duration=field("walktime"), card_time=unescape(times[0]) if times else None,
                tags=[tag for tag in TAGS if tag in classes.split()], url=link)


def parse(page):
    if "</html>" not in page or "\ufffd" in page or 'rel="next"' in page:
        raise ValueError("Incomplete or paged directory")
    total, = re.findall(r'show all<span class="walk-counter">\((\d+)\)</span>', page)
    cards = re.findall(r'<li id="find-a-walk_.*?</li>', page, re.S)
    if (len(cards) < MINIMUM or len(cards) != page.count('data-walkid=') or len(cards) > int(total)
            or len(cards) != page.count('class="find-a-walk-inner"')
            or any(f'<label for="{tag}">' not in page for tag in TAGS)):
        raise ValueError("Inconsistent directory counts or filters")
    rows = [walk(card) for card in cards]
    if len(set(re.findall(r'data-walkid="(\d+)"', page))) != len(rows) or len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate walk")
    return int(total), rows


def lookup(args):
    place = plain(args.place) if args.place else ""
    if args.place is not None and not place:
        raise Invalid("Supply a walk name, park, trail or region")
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.walkingsa.org.au"}, timeout=30, max_bytes=4000000)
    advertised, rows = parse(page)
    matches = [r for r in rows if all(tag in r["tags"] for tag in args.tag)
               and any(place in plain(r[k]) for k in ("name", "region", "trail", "park"))]
    if not matches:
        raise Invalid(f"No match among {len(rows)} cards ({advertised} advertised). Coverage partial.")
    meta = provenance(URL, OWNER, licence=CREDIT)
    meta.update(listed=len(rows), advertised=advertised, total_matches=len(matches), returned=len(matches),
                paging_complete=True, partial_coverage=True, notice=NOTE)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="substring of walk name, park, longer trail or region")
    parser.add_argument("--tag", choices=TAGS, action="append", default=[], help="require each specified tag")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Unusable walks directory. {exc}", provenance(URL, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], CREDIT)
        print(f"{meta['returned']} of {meta['listed']} cards ({meta['advertised']} advertised).", NOTE)
        for row in data["results"]:
            length = row["distance_km"]
            print(row["name"], *(row[k] for k in ("park", "region", "trail") if row[k]),
                  f"{length:g} km" if length is not None else "distance unknown",
                  row["duration"] or "duration unknown", "card time " + (row["card_time"] or "unknown"),
                  ", ".join(row["tags"]), row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
