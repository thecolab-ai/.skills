#!/usr/bin/env python3
"""Find Ryman Healthcare retirement village listings in New Zealand."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Ryman Healthcare"
SITE = "https://www.rymanhealthcare.co.nz"
DIRECTORY = SITE + "/retirement-villages"
OPTIONS = {"townhouse": "Townhouse", "apartment": "Apartment", "assistedliving": "Assisted Living",
           "resthome": "Rest Home", "hospital": "Hospital", "dementia": "Dementia", "respite": "Respite",
           "palliativecare": "Palliative Care"}
NOTE = ("Finder tags include planned services. A missing label does not confirm opening. "
        "Directory update date, current services and vacancies unknown. Regions are Ryman groupings.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable village field.")
    text = " ".join(html.unescape(value).split())
    if not text:
        raise ValueError("Blank village field.")
    return text


def parse_card(card, name, url, location):
    if not re.fullmatch(re.escape(DIRECTORY) + r"/[a-z0-9-]+/[a-z0-9-]+", url):
        raise ValueError("Unexpected village link.")
    region, = re.findall(r'<div class="card__intro">([^<>]+)</div>', card)
    address, = re.findall(r'location-marker-icon"></use></svg>\s*([^<>]+)</div>', card)
    if (clean(region) != clean(location["region_name"])
            or clean(address) != clean(location["village_address"])):
        raise ValueError("Map and card location disagree.")
    tags, = re.findall(r'data-living-options="([^"]+)"', card)
    codes = tags.split(",")
    if (not isinstance(location["living_options"], list) or sorted(codes) != sorted(location["living_options"])
            or len(codes) != len(set(codes)) or not set(codes) <= OPTIONS.keys()):
        raise ValueError("Invalid or conflicting living options.")
    labels = re.findall(r'<div class="card__label"[^>]*>\s*([^<>]+)</div>', card)
    label = None if location["label"] is None else clean(location["label"]["name"])
    if ([clean(v) for v in labels] != ([label] if label else []) or card.count("card__label") != len(labels)
            or label == ""):
        raise ValueError("Missing or changed development label.")
    phone = None
    numbers = re.findall(r'<a class="card__info-link" href="callto://([^"]+)">([^<>]+)</a>', card)
    if len(numbers) == 1:
        target, displayed = numbers[0]
        number = " ".join(html.unescape(displayed).split())
        digits = number.replace(" ", "")
        linked = "".join(html.unescape(unquote(target)).split())
        if re.fullmatch(r"0[0-9]{8,14}", digits) and digits == linked:
            phone = number
    return dict(name=name, address=clean(address), region=clean(region), development_label=label,
                listed_options=[OPTIONS[k] for k in codes], url=url, phone=phone)


def parse(page):
    skipped = []
    source_page = page
    page = re.sub(r"<!--.*?-->|<template\b[^>]*>.*?</template>", "", page, flags=re.I | re.S)
    if page.count("</html>") != 1 or "<title>Retirement Villages" not in page:
        raise ValueError("Incomplete Ryman directory.")
    options = re.findall(r'<label for="option_([a-z]+)">([^<>]+)</label>', page)
    if sorted(options) != sorted(OPTIONS.items()):
        raise ValueError("Changed finder options.")
    source, = re.findall(r'<script type="application/json">(.*?)</script>', page, re.S)
    locations = json.loads(source)
    if not isinstance(locations, list):
        raise ValueError("Expected village map records.")
    visible = {}
    unnamed = []
    for position, location in enumerate(locations, 1):
        if isinstance(location, dict) and location.get("hidden") is True:
            continue
        try:
            name = clean(location["village_name"])
        except (ValueError, KeyError, TypeError):
            unnamed.append(f"map row {position}")
            continue
        # A duplicate name cannot unambiguously corroborate a card.
        visible[name] = location if location.get("hidden") is False and name not in visible else None
    cards = page.split('<div class="card" ')[1:]
    if re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|[?&]page=""", page, re.I):
        raise ValueError("Paged village directory.")
    if re.search(r"service unavailable|temporarily unavailable|unable to load|under maintenance", page, re.I):
        raise ValueError("Directory unavailable.")
    if not cards and (visible or unnamed or re.search(r"card__|unavailable|maintenance|\ufffd", source_page, re.I)):
        raise ValueError("Unverified empty directory.")
    # Check all card identities before trusting a link or consuming a map entry.
    candidates = []
    names = Counter()
    urls = Counter()
    for position, card in enumerate(cards, 1):
        label = f"card {position}"
        try:
            (link, title), = re.findall(r'<a class="card__link" href="([^"]+)">([^<>]+)</a>', card)
            name = clean(title)
            url = urljoin(SITE, link)
        except ValueError:
            skipped.append(label)
            continue
        candidates.append((card, name, url, f"{label} ({name})"))
        names[name] += 1
        urls[url] += 1
    rows = []
    for card, name, url, label in candidates:
        location = visible.pop(name, None)
        if names[name] != 1 or urls[url] != 1 or location is None:
            skipped.append(label)
            continue
        try:
            row = parse_card(card, name, url, location)
        except (ValueError, KeyError, TypeError):
            skipped.append(label)
            continue
        rows.append(row)
    skipped.extend(unnamed)
    skipped.extend(f"map only ({name})" for name in visible)
    return rows, skipped, len(cards)


def run(argv):
    meta = provenance(DIRECTORY, OWNER)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("place", help="Village, region, address fragment or postcode")
        parser.add_argument("--option", type=lambda value: plain(value).replace(" ", ""), choices=OPTIONS)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        term = plain(args.place.strip())
        if not any(c.isalnum() for c in term) or (term.isdecimal() and len(term) != 4):
            raise Invalid("Supply a place, village or four-digit postcode.")
        raw, _, final = nzfetch.fetch_bytes(DIRECTORY, allowed_hosts={"www.rymanhealthcare.co.nz"}, timeout=12, max_bytes=1_000_000)
        if final not in (DIRECTORY, DIRECTORY + "/"):
            raise ValueError("Unexpected directory redirect")
        source = raw.decode("utf-8")
        meta = provenance(DIRECTORY, OWNER)
        records, skipped, scanned = parse(source)
        rows = []
        for row in records:
            if args.option and OPTIONS[args.option] not in row["listed_options"]:
                continue
            if term.isdecimal():
                match = row["address"].endswith(" " + term)
            else:
                match = any(term in plain(row[k]) for k in ("name", "region", "address"))
            if match:
                rows.append(row)
        note = NOTE
        if skipped:
            warning = f"Skipped {len(skipped)} unverified records: " + ", ".join(skipped)
            if not rows:
                raise ValueError("No verified match. " + warning)
            note += " " + warning
        if records and not rows:
            raise Invalid("No matching directory entry. Some addresses omit postcodes.")
        meta.update(total=len(rows), returned=len(rows), scanned=scanned,
                    skipped_count=len(skipped), skipped_rows=skipped, paging_complete=True,
                    note=note, directory_updated=None)
        if not records:
            meta["note"] += " No villages listed. Availability unknown."
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), provenance(DIRECTORY, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Could not verify village directory: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {DIRECTORY} | retrieved {meta['retrieved_at']}")
        print(meta["total"], "matches among", meta["scanned"], "villages.", meta["note"])
        for row in out["results"]:
            print(row["name"], row["development_label"] or "No development label", row["region"], sep=" | ")
            print(row["address"], row["phone"] or "Phone unknown", ", ".join(row["listed_options"]), row["url"], sep=" | ")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
