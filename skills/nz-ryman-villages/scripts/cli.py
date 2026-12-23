#!/usr/bin/env python3
"""Find Ryman Healthcare retirement village listings in New Zealand."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urljoin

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


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable village field.")
    return " ".join(html.unescape(value).split())


def fold(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def parse(page):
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
    for location in locations:
        if location["hidden"] is True:
            continue
        name = clean(location["village_name"])
        if location["hidden"] is not False or name in visible:
            raise ValueError("Unknown visibility or repeated village.")
        visible[name] = location
    cards = page.split('<div class="card" ')[1:]
    if not cards or len(cards) != len(visible) or page.count('class="card__link"') != len(cards):
        raise ValueError("Map and directory differ or are empty.")
    rows = []
    for card in cards:
        (link, title), = re.findall(r'<a class="card__link" href="([^"]+)">([^<>]+)</a>', card)
        name = clean(title)
        url = urljoin(SITE, link)
        if not re.fullmatch(re.escape(DIRECTORY) + r"/[a-z0-9-]+/[a-z0-9-]+", url):
            raise ValueError("Unexpected village link.")
        location = visible.pop(name)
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
                or label not in {None, "Planned Village", "Under Construction"}):
            raise ValueError("Missing or changed development label.")
        rows.append(dict(name=name, address=clean(address), region=clean(region), development_label=label,
                         listed_options=[OPTIONS[k] for k in codes], url=url))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate village links.")
    return rows


def run(argv):
    meta = provenance(DIRECTORY, OWNER)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("place", help="Village, region, address fragment or postcode")
        parser.add_argument("--option", choices=OPTIONS)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        term = fold(args.place.strip())
        if not any(c.isalnum() for c in term) or (term.isdecimal() and len(term) != 4):
            raise Invalid("Supply a place, village or four-digit postcode.")
        source = nzfetch.fetch_text(DIRECTORY, allowed_hosts={"www.rymanhealthcare.co.nz"},
                                    timeout=12, max_bytes=1_000_000)
        meta = provenance(DIRECTORY, OWNER)
        records = parse(source)
        rows = []
        for row in records:
            if args.option and OPTIONS[args.option] not in row["listed_options"]:
                continue
            if term.isdecimal():
                match = row["address"].endswith(" " + term)
            else:
                match = any(term in fold(row[k]) for k in ("name", "region", "address"))
            if match:
                rows.append(row)
        if not rows:
            raise Invalid("No matching directory entry. Some addresses omit postcodes.")
        meta.update(total=len(rows), returned=len(rows), scanned=len(records), paging_complete=True,
                    note=NOTE, directory_updated=None)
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
        print(meta["total"], "matches among", meta["scanned"], "villages.", NOTE)
        for row in out["results"]:
            print(row["name"], row["development_label"] or "No development label", row["region"], sep=" | ")
            print(row["address"], ", ".join(row["listed_options"]), row["url"], sep=" | ")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
