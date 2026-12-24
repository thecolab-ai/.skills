#!/usr/bin/env python3
"""Read Transport Canberra Park and Ride locations and permit markers."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Transport Canberra, ACT Government"
HOST = "www.transport.act.gov.au"
URL = "https://www.transport.act.gov.au/travel-options/bus/park-and-ride"
ZONE = "Australia/Sydney"
LICENCE = "ACT Government copyright. Personal or internal non-commercial use only."
NOTE = ("Location listings only. Unlabelled sites have unknown permit conditions. "
        "Parking is first come, first served. Availability, current rules and eligibility unknown.")
LABELS = {"(permit required)": "required", "(permit and non-permit spaces)": "mixed", "": "unmarked"}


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


def one(pattern, text):
    value, = re.findall(pattern, text, re.S)
    return value


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def location(item, district):
    labels = re.findall(r"<strong>(.*?)</strong>", item, re.S)
    marker = clean(labels[0]) if labels else ""
    if (marker not in LABELS or len(labels) != item.count("<strong") or len(labels) > 1
            or (labels and not marker)):
        raise ValueError("Unexpected permit label")
    site = clean(re.sub(r"<strong>.*?</strong>", "", item, flags=re.S))
    name, access = site.split(": ", 1)
    if not name or not access or "permit" in site.casefold():
        raise ValueError("Missing address or unexpected permit wording")
    return dict(district=district, site=name, access=access, permit_label=marker or None,
                marking=LABELS[marker])


def parse(page, args, meta):
    source = page
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete Park and Ride page")
    empty_page.no_next_page(source)
    raw = one(r'<meta name="dcterms.date" content="([^"]+)"', page)
    stamp = datetime.strptime(raw, "%d-%m-%Y").date()
    today = datetime.now(ZoneInfo(ZONE)).date()
    if stamp > today:
        raise ValueError("Future page date")
    count = int(one(r"There are (\d+) Park and Ride locations", page))
    listing = page.split('<h2 id="locations">Park and Ride locations</h2>')[1].split("<h2")[0]
    if "first come, first served" not in listing:
        raise ValueError("Changed parking conditions")
    pattern = (r"aria-controls='([0-9]+-[0-9]+)'>([^<>]+)</a>\s*"
               r'<div class="uikit-accordion__body [^"]*"[^>]*id="([^"]+)">\s*'
               r'<div class="uikit-accordion__body-wrapper">\s*<ul[^>]*>(.*?)</ul>')
    groups = re.findall(pattern, listing, re.S)
    if (count and not groups) or len(groups) != listing.count("uikit-accordion__body-wrapper"):
        raise ValueError("Incomplete district listing")
    if not count:
        empty_page.check(source, notice="There are 0 Park and Ride locations")
        if re.search(r"<li[\s>]", listing.replace("<li></li>", "")):
            raise ValueError("Zero count above a page that lists locations")
    rows = []
    districts = set()
    for control, heading, key, block in groups:
        district = clean(heading)
        if key != control or not district or district in districts:
            raise ValueError("Missing or repeated district")
        districts.add(district)
        entries = re.findall(r"<li>(.*?)</li>", block, re.S)
        if len(entries) != block.count("<li"):
            raise ValueError("Changed location list")
        rows.extend(location(item, district) for item in entries)
    if len(rows) != count or len({(r["district"], r["site"]) for r in rows}) != count:
        raise ValueError("Location total differs from published count or duplicate site")
    query = args.search if args.search else ""
    matches = [r for r in rows if (not args.marking or r["marking"] == args.marking)
               and any(query in plain(r[k]) for k in ("district", "site", "access"))]
    if rows and not matches:
        raise InputError("No matching site or district. Permit conditions and availability unknown")
    meta.update(latest_data=str(stamp), date_type="dcterms.date", timezone=ZONE, total=count,
                page_over_year_old=(today - stamp).days > 365, returned=len(matches),
                paging_complete=True, warning=NOTE)
    if not rows:
        meta["warning"] += " No locations listed. Permit conditions and availability are unknown."
    return result_envelope(matches, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", type=plain, help="district, site name or access text")
    parser.add_argument("--marking", choices=list(LABELS.values()), help="published permit marker")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search == "":
            raise InputError("Enter text to search for")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000, same_page=True)
        return parse(page, args, provenance(URL, OWNER, licence=LICENCE))
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Canberra time zone data"
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked) or getattr(exc, "status", None) == 405
        message = f"network error: {exc}"
        if blocked and not isinstance(exc, nzfetch.RateLimited):
            message += ". Transport Canberra can refuse cloud connections. Try a home connection."
        return error_envelope(4 if blocked else 5, message, provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, IndexError) as exc:
        code, message = 6, f"Cannot verify Park and Ride list: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | page date {meta['latest_data']} | retrieved {meta['retrieved_at']} | {URL}")
        print(f"{meta['returned']} of {meta['total']} sites | {meta['warning']}")
        if meta["page_over_year_old"]:
            print("Page date more than one year old")
        for r in data["results"]:
            print(r["district"], r["site"], r["access"], r["permit_label"] or "permit conditions unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
