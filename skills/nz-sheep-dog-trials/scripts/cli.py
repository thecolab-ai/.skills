#!/usr/bin/env python3
"""Canonical Python CLI for nz-sheep-dog-trials."""
from __future__ import annotations

import argparse
import unicodedata
import html
from pathlib import Path
import re
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from datetime import datetime

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.nzsheepdogs.co.nz/waikato"
PUBLISHER = "New Zealand Sheep Dog Trial Association Inc."
LICENCE = "© NZSDTA, no open licence identified"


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


HOST = "www.nzsheepdogs.co.nz"
BASE = "https://" + HOST + "/"
NOTICES = BASE + "cancellations-postponements-datechanges"
# Minimum number of 2027 labels observed on each regional page.
CENTRES = {
    "northland": ("northland", "NORTHLAND", 13),
    "waikato": ("waikato", "WAIKATO", 10),
    "king-country": ("kingcountry", "KING COUNTRY", 11),
    "taranaki": ("taranaki", "TARANAKI", 7),
    "wanganui": ("wanganui", "WANGANUI", 13),
    "wairarapa-shb": ("wairarapasouthernhawkesbay", "WAIRARAPA SHB", 13),
    "hawkes-bay": ("hawkesbay", "HAWKE'S BAY", 13),
    "poverty-bay": ("povertybay", "POVERTY BAY", 10),
    "marlborough-nelson": ("marlborough-nelson", "MARLB-NELSON", 11),
    "canterbury": ("canterbury", "CANTERBURY", 0),
    "north-otago": ("northotago", "NTH OTAGO", 0),
    "otago": ("otago", "OTAGO", 0),
    "southland": ("southland", "SOUTHLAND", 1),
}
NOTE = ("Only centre button labels marked 2027. Partial calendar, update dates and event status unknown. "
        "Dates as printed in NZ. Read the separate national change notices even for a filtered result. "
        "Other calendars may disagree. Check with the club.")


def centre_key(text):
    name = plain(text)
    # The navigation, notices and short page title use different centre labels.
    if re.fullmatch(r"wairarapa\s*(?:&|and|/)\s*southern hawkes bay", name):
        return "wairarapa-shb"
    for key, (_, title, _) in CENTRES.items():
        if name in (plain(key), plain(title)):
            return key
    return text


def club_matches(term, label):
    text = plain(label)
    if term in text:
        return True
    # The centre and change notice can use different abbreviations for a club.
    name = re.sub(r" (?:cc|cdc|cdtc|sdtc|dtc)$", "", term)
    return name != term and bool(re.search(r"\b" + re.escape(name) + r" (?:cc|cdc|cdtc|sdtc|dtc)\b", text))


def clean(s):
    return " ".join(html.unescape(s).replace("\u200b", "").split())


def verify(page):
    if re.search(r"<(?:title|h1)\b[^>]*>[^<]*\b(?:maintenance|unavailable|access denied|unable to load)\b",
                 page, re.I):
        raise ValueError("Source unavailable")
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page or re.search(
            r"""rel\s*=\s*['"]?next\b|data-testid="pagination""", page, re.I)):
        raise ValueError("Incomplete or paginated NZSDTA page")


def listings(page, centre, skipped=None):
    verify(page)
    _, title, minimum = CENTRES[centre]
    if not re.search(r"<title>" + re.escape(title) + r"\s*[/|]\s*NZSDTA</title>", page):
        raise ValueError("Unexpected regional page")
    pairs = re.findall(r'<(?:button|a) ([^>]*)>[^<]*<span[^>]*>[^<]*'
                       r'<span[^>]*data-testid="stylablebutton-label">([^<]*)</span>', page)
    if not len(pairs) == page.count('data-testid="stylablebutton-label"') == page.count('wixui-button__label" data-testid'):
        raise ValueError("Changed listing format")
    labels = []
    rejected = []
    inconsistent = False
    year = re.compile(r"(?<!\d)2027(?!\d)")
    for attrs, text in pairs:
        aria = re.findall(r'aria-label="([^"]*)"', attrs)
        label = clean(text)
        if not label or len(aria) != 1 or clean(aria[0]) != label:
            inconsistent = True
            accessible = clean(aria[0]) if aria else ""
            if year.search(label) or year.search(accessible):
                rejected.append(label if year.search(label) else accessible)
            elif not label and not accessible:
                raise ValueError("Unidentified regional button")
            continue
        if year.search(label):
            labels.append(label)
    if skipped is not None:
        skipped.extend(rejected)
    if not labels:
        # These three live results pages still show the previous season.
        # Navigation buttons alone cannot establish that the schedule is empty.
        previous = {"canterbury": ("Canterbury", 19), "north-otago": ("North Otago", 16),
                    "otago": ("Otago", 16)}
        region, count = previous.get(centre, ("", 0))
        if (inconsistent or minimum or not region or len(pairs) < count
                or not any(f"2026 {region} Centre Championships" in clean(text) for _, text in pairs)
                or re.search(r"\b(?:maintenance|unavailable|unable to load)\b", page, re.I)):
            raise ValueError("Cannot verify the centre's 2027 listings. Check NZSDTA.")
    if len(labels) + len(rejected) < minimum or len(labels) != len(set(labels)):
        raise ValueError("Fewer or duplicate 2027 labels, check the centre page")
    return labels


def notices(page, skipped=None):
    verify(page)
    blocks = re.findall(r'data-testid="richTextElement">(.*?)</div>', page, re.S)
    lines = [clean(re.sub("<[^>]+>", " ", b)) for b in blocks]
    if (len(lines) < 5 or len(lines) != page.count('data-testid="richTextElement"')
            or lines[2] != "CANCELLATIONS, POSTPONEMENTS & DATE CHANGES"
            or not re.fullmatch(r"© \d{4} New Zealand Sheep Dog Trial Association Inc\.", lines[-1])
            or any(re.search(r"\b(?:error|unavailable|maintenance|unable to load)\b",
                             re.sub(r"\b(?:venue|grounds?) (?:is |are )?unavailable\b", "", line, flags=re.I), re.I)
                   for line in lines[3:-1])
            or not all(lines[:3])):
        raise ValueError("Missing or changed national notices")
    updates = []
    for index, (line, block) in enumerate(zip(lines[3:-1], blocks[3:-1]), 1):
        if not line or re.search(r"<(?:a|img)\b", block):
            if skipped is not None:
                skipped.append(line or f"national notice #{index}")
        else:
            updates.append(line)
    if not updates:
        raise ValueError("No verifiable national notices")
    return updates


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=1_200_000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def read(argv):
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    parser = ArgumentParser(description="NZSDTA 2027 regional listings and national changes", allow_abbrev=False)
    parser.add_argument("centre", type=centre_key, choices=CENTRES)
    parser.add_argument("--club", help="case-insensitive substring in the centre listing")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.club or "")
        if args.club is not None and not any(c.isalpha() for c in term):
            raise InputError("Supply part of a club name")
        url = BASE + CENTRES[args.centre][0]
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        skipped = []
        labels = listings(fetch(url), args.centre, skipped)
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        meta.update(centre=args.centre, year=2027, updated_at=None, total=len(labels) + len(skipped),
                    paging_complete=True, partial=True, scope=NOTE,
                    calendar_year_past=datetime.now(NZ).year > 2027, notices_url=NOTICES)
        rows = [dict(listing=label) for label in labels if club_matches(term, label)]
        # A change can use a different club suffix from the regional label.
        missed_labels = len(skipped)
        updates = notices(fetch(NOTICES), skipped)
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped))
        if term:
            meta["matching_notices"] = [note for note in updates if club_matches(term, note)]
        meta.update(national_notices=updates, notices_retrieved_at=provenance(NOTICES, PUBLISHER)["retrieved_at"],
                    notices_updated_at=None, notices_count=len(updates), returned=len(rows))
        if missed_labels and not rows:
            raise ValueError("Incomplete regional listings. Cannot establish a club match.")
        if labels and not rows:
            raise InputError("No matching 2027 label on the centre page. Check the national notices.")
        if not labels:
            meta["scope"] += " None listed for 2027 on this centre page. National notices may still give dates."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"NZSDTA listings or changes unavailable: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    data = read(argv)
    m = data["meta"]
    if m.get("skipped") and "--json" not in argv:
        print(f"Skipped {m['skipped_count']} records:", ", ".join(m["skipped"]), file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"NZSDTA {m['centre']} | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']} of {m['total']} labels on one page | {m['scope']}")
        if m["calendar_year_past"]:
            print("Historical calendar year.")
        for row in data["results"]:
            print(row["listing"])
    if "--json" not in argv and "national_notices" in m:
        stream = sys.stderr if "error" in data else sys.stdout
        print(f"National notices (all centres) | {NOTICES} | retrieved {m['notices_retrieved_at']}", file=stream)
        for notice in m["national_notices"]:
            prefix = "Club match | " if notice in m.get("matching_notices", []) else ""
            print(prefix + notice, file=stream)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
