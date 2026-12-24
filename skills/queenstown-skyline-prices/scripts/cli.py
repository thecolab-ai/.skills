#!/usr/bin/env python3
"""Read advertised Queenstown packages from a single Skyline price page."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch

OWNER = "Skyline Queenstown (Skyline Enterprises Limited)"
HOST = "queenstown.skyline.co.nz"
BASE = f"https://{HOST}/pricing-and-packages/"
PAGES = {
    "gondola": ("gondola-pricing-and-packages", "Queenstown Gondola Pricing & Packages"),
    "luge": ("pricing-queenstown-luge", "Queenstown Luge Pricing & Packages"),
    "dining": ("pricing-and-packages-stratosfare", "Stratosfare Queenstown Dining Packages"),
    "stargazing": ("stargazing-pricing-packages", "Stargazing Pricing & Packages"),
}
GROUPS = (["Adult", "Child"], ["Family of 5", "Family of 4", "Family of 3"],
          ["成人", "儿童"], ["5口之家", "4口之家", "3口之家"])
WARNING = ("Undated price page. Availability, final charges and family composition unknown. "
           "Additional age, height and peak holiday restrictions may apply. No eligibility assessment.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def card(block, key):
    title, = re.findall(r'<h[34] class="[^"]+_packageTitle">(.*?)</h[34]>', block, re.S)
    name = clean(title)
    descriptions = re.findall(r'<p class="[^"]+_packageDescription">(.*?)</p>', block, re.S)
    if len(descriptions) > 1 or not name:
        raise ValueError("Missing or changed package label")
    description = clean(descriptions[0]) if descriptions else ""
    if key == "stargazing" and description not in ("Tour Language: English", "语言：普通话"):
        raise ValueError("Missing tour language")
    if "Upgrade" in name and "as an upgrade" not in description:
        raise ValueError("Missing upgrade restriction")
    if not name.startswith("Gondola") and "Upgrade" not in name:
        name = "Gondola + " + name
    body = clean(block)
    expected = " ".join(x for x in (name, description) if x) + " "
    if not body.startswith(expected) or not body.endswith(" BOOK NOW"):
        raise ValueError("Changed package prefix or conditions")
    amounts = body[len(expected):-len(" BOOK NOW")].split(" | ")
    prices = {}
    for value in amounts:
        match = re.fullmatch(r"(.+?) \$(\d+(?:\.\d{2})?)|(成人|儿童)(\d+(?:\.\d{2})?)NZD", value)
        if not match:
            raise ValueError("Unexpected price format")
        prices[match[1] or match[3]] = match[2] or match[4]
    if list(prices) not in GROUPS or len(prices) != len(amounts):
        raise ValueError("Incomplete price groups")
    return dict(package=name, note=description or None, prices_nzd=prices)


def conditions(main, key):
    text = clean(main)
    notes = []
    if key in ("luge", "gondola"):
        listing, = re.findall(key.title() + r' Conditions:</h[34]>\s*<ul[^>]*>(.*?)</ul>', main, re.S)
        notes = [clean(x) for x in re.findall(r"<li>(.*?)</li>", listing, re.S)]
        checks = ["Adult =", "Child =", "Pre-Schooler =", "Infants", "tandem"]
        if key == "gondola":
            checks.append("as an upgrade")
        if not all(word in " ".join(notes) for word in checks) or len(notes) != listing.count("<li"):
            raise ValueError("Missing age or upgrade notes")
        if key == "luge":
            restriction, = re.findall(r"Unlimited Luge is unavailable [^.]+\.", text)
            notes.append(restriction)
    elif key == "stargazing":
        age, = re.findall(r"There is a minimum age of \d+ for Stargazing tours\.", text)
        language, = re.findall(r"语言：普通话 （[^）]+）", text)
        notes = [age, language + " (year unspecified)"]
    return notes


def parse(page, key):
    if "</html>" not in page or "\ufffd" in page or 'rel="next"' in page:
        raise ValueError("Unexpected or incomplete package page")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", main, re.S)
    if clean(heading) != PAGES[key][1]:
        raise ValueError("Wrong price page")
    cards = [a for a in re.findall(r"<a\b[^>]*>(.*?)</a>", main, re.S) if "_packageTitle" in a]
    if not cards or main.count('_packageTitle"') != len(cards) or clean(main).count("BOOK NOW") != len(cards):
        raise ValueError("Missing or partial package list")
    rows = [card(a, key) for a in cards]
    signatures = {(r["package"], r["note"], tuple(r["prices_nzd"])) for r in rows}
    if len(signatures) != len(rows) or {len(r["prices_nzd"]) for r in rows} != {2, 3}:
        raise ValueError("Duplicate or missing package types")
    return rows, conditions(main, key)


def lookup(url, key, query):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
    rows, notes = parse(page, key)
    matches = [r for r in rows if plain(query) in plain(" ".join([r["package"], r["note"] or "",
                                                                *r["prices_nzd"]]))]
    if not matches:
        raise Invalid("No matching package on selected page. Other offers unknown")
    meta = provenance(url, OWNER, licence="© Skyline Enterprises Limited. No open licence found.")
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, currency="NZD",
                conditions=notes, warning=WARNING)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("page", choices=PAGES)
    parser.add_argument("--find", help="Substring of package, note or price group")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.find is not None and not plain(args.find):
            raise Invalid("Supply non-empty search text")
        url = BASE + PAGES[args.page][0] + "/"
        data = lookup(url, args.page, (args.find or "").strip())
    except (ValueError, KeyError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"Package prices unknown. {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(url, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], "packages | NZD | one page complete")
        print(WARNING, *meta["conditions"], sep="\n")
        for r in data["results"]:
            print(r["package"], r["note"] or "", " | ".join(f"{k} ${v}" for k, v in r["prices_nzd"].items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
