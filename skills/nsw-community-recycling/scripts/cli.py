#!/usr/bin/env python3
"""Find NSW EPA Community Recycling Centre listings and household item categories."""
import html, re, unicodedata
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.epa.nsw.gov.au"
URL = ("https://www.epa.nsw.gov.au/Your-environment/Recycling-and-reuse/"
       "household-recycling-overview/find-crcs-or-hcco")
OWNER = "NSW Environment Protection Authority"
NOTICE = ("Households only. Includes mobile services. Preserve restrictions and site notes. "
          "Current opening and acceptance unknown. Date applies to the finder page only.")


ITEM_ALIASES = {
    "aerosol": "aerosols", "car battery": "car batteries", "fire extinguisher": "fire extinguishers",
    "gas bottle": "gas bottles", "household battery": "household batteries", "motor oil": "motor oils",
    "other oil": "other oils", "smoke detector": "smoke detectors",
    "embedded battery": "embedded batteries", "embedded battery site": "embedded batteries",
}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--council", help="part of the EPA council or regional organisation label")
    p.add_argument("--place", help="text in site name or description, including address")
    p.add_argument("--item", help="EPA household item category or explicit Embedded Battery Site marker")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        p.error("limit must be 1–100 and offset nonnegative")
    for key in ("council", "place", "item"):
        value = getattr(args, key)
        if value is not None:
            if not plain(value):
                p.error(f"empty {key} filter")
            setattr(args, key, plain(value))
    args.item = ITEM_ALIASES.get(args.item, args.item)
    return args


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("invalid listing field")
    return value.strip()


class NoteText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"br", "p", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"p", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.cdata_elem:
            self.parts.append(data)


def notes(value):
    parser = NoteText()
    parser.feed(text(value))
    parser.close()
    lines = "".join(parser.parts).splitlines()
    return text("\n".join(" ".join(line.split()) for line in lines if line.strip()))


def phone_warnings(description):
    warnings = []
    pattern = r'<a\b[^>]*\shref\s*=\s*["\']tel:([^"\']+)["\'][^>]*>(.*?)</a>'
    for target, label in re.findall(pattern, description, re.I | re.S):
        try:
            displayed = re.sub(r"\D", "", notes(label))
        except ValueError:
            continue  # An icon-only link has no visible number to compare.
        number = re.sub(r"\D", "", target)
        if number and displayed and displayed != number:
            warnings.append(f"Published phone {displayed} differs from telephone link {number}. Number unverified.")
    return warnings


def record(pin):
    items = pin["household_items"]
    if not isinstance(items, list) or not items:
        raise ValueError("missing item list")
    lon, lat = pin["location"]["lng"], pin["location"]["lat"]
    if not (140 < lon < 154 and -38 < lat < -28):
        raise ValueError("invalid NSW point")
    try:
        site_notes = notes(pin.get("description"))
    except ValueError:
        site_notes = None
    directions = pin.get("get_directions")
    url = directions.get("uri") if isinstance(directions, dict) else None
    if not isinstance(url, str) or not re.fullmatch(r"https://maps[.]app[.]goo[.]gl/[a-zA-Z0-9]+", url):
        url = None
    warnings = phone_warnings(pin["description"]) if site_notes else []
    return dict(id=text(pin["id"]), name=text(pin["title"]), council=text(pin["council"]["title"]),
                site_notes=site_notes, household_items=[text(i["title"]) for i in items],
                longitude=lon, latitude=lat, directions_url=url, warnings=warnings)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=3000000, expect_json=False)
    target, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != target.scheme or actual.hostname != target.hostname
            or actual.path.removesuffix("/") != target.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8")


# Mark the affected pin, including a duplicate inside an item or location.
# An object key cannot collide with any string in the published JSON.
DUPLICATE = object()


def unique_fields(pairs):
    record = dict(pairs)
    for value in record.values():
        children = value if isinstance(value, list) else [value]
        if any(isinstance(child, dict) and DUPLICATE in child for child in children):
            record[DUPLICATE] = True
            break
    if len(record) != len(pairs):
        record[DUPLICATE] = True
    return record


class PageLinks(HTMLParser):
    has_next = False

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "area", "link"}:
            for name, value in attrs:
                if name == "rel" and value and "next" in value.lower().split():
                    self.has_next = True


def has_next_page(page):
    links = PageLinks()
    try:
        links.feed(page)
        links.close()
    except AssertionError as exc:
        raise ValueError("Malformed HTML declaration") from exc
    return links.has_next


def lookup(args):
    page = fetch_page(URL)
    if has_next_page(page):
        raise ValueError("Unexpected pagination. Source may be incomplete.")
    dates = re.findall(r'<time datetime="([0-9-]+)"[^>]*>\s*Updated ', page)
    datasets = re.findall(r' data-crc-pins="([^"]+)"', page)
    if len(dates) != 1 or len(datasets) != 1 or "</html>" not in page:
        raise ValueError("missing or ambiguous directory or update date")
    updated = date.fromisoformat(dates[0])
    age = datetime.now(ZoneInfo("Australia/Sydney")).date() - updated
    if age.days < 0:
        raise ValueError("directory future dated")
    warning = NOTICE
    if age.days > 366:
        warning = f"Directory last updated {updated}. Listings may be outdated. " + NOTICE
    pins = json.loads(html.unescape(datasets[0]), object_pairs_hook=unique_fields)
    if not isinstance(pins, list) or not pins:
        raise ValueError("missing directory records")
    count = len(pins)
    ids = Counter(pin["id"].strip() for pin in pins
                  if isinstance(pin, dict) and DUPLICATE not in pin and isinstance(pin.get("id"), str))
    assets, skipped, missing = [], [], []
    for index, pin in enumerate(pins, 1):
        try:
            if isinstance(pin, dict) and DUPLICATE in pin:
                raise ValueError("Duplicate JSON field")
            asset = record(pin)
            if ids[asset["id"]] > 1:
                raise ValueError("duplicate ID")
        except (ValueError, KeyError, TypeError, AssertionError) as exc:
            name = pin.get("title") if isinstance(pin, dict) else None
            name = name.strip() if isinstance(name, str) else ""
            skipped.append(dict(position=index, name=name or None, reason=str(exc)))
            continue
        assets.append(asset)
        if asset["site_notes"] is None:
            missing.append(asset["id"])
    if not assets:
        raise ValueError(f"No readable unique centres. Skipped {len(skipped)} rows {skipped}.")
    coverage = ""
    if skipped:
        labels = [f"{r['position']} ({r['name'] or 'unnamed'})" for r in skipped]
        coverage += f"Skipped {len(skipped)} unreadable or duplicate rows {', '.join(labels)}. "
    if missing:
        coverage += f"Centres with unknown hours and notes: {len(missing)} (IDs {', '.join(missing)}). "
    if coverage:
        coverage += "Matches may be incomplete. "
        warning = coverage + warning
    if args.council:
        assets = [a for a in assets if args.council in plain(a["council"])]
    if args.item and args.item != "embedded batteries":
        assets = [a for a in assets if any(args.item == plain(item) for item in a["household_items"])]
    if args.bbox:
        w, s, e, n = args.bbox
        assets = [a for a in assets if w <= a["longitude"] <= e and s <= a["latitude"] <= n]
    missing_place = args.place and any(a["site_notes"] is None for a in assets)
    if args.place:
        assets = [a for a in assets if args.place in plain(a["name"]) or args.place in plain(a["site_notes"] or "")]
    missing_marker = args.item == "embedded batteries" and any(a["site_notes"] is None for a in assets)
    if args.item == "embedded batteries":
        # This is a separate designation in site notes, not household batteries.
        assets = [a for a in assets if any(plain(line.lstrip("*")) == "embedded battery site"
                                          for line in (a["site_notes"] or "").splitlines())]
    total = len(assets)
    if not total and (skipped or missing_place or missing_marker):
        raise ValueError(coverage + "No confirmed match in partial results")
    if not total:
        raise InvalidInput(coverage + "No matching EPA listings. Check the place, council or item category.")
    if args.offset >= total:
        raise InvalidInput(coverage + f"offset outside {total} matches")
    assets.sort(key=lambda a: a["name"])
    page = assets[args.offset:args.offset + args.limit]
    end = args.offset + len(page)
    meta = provenance(URL, OWNER, licence="CC BY 4.0 unless excluded", latest_data=updated.isoformat())
    meta.update(skipped_count=len(skipped), skipped=skipped)
    if args.item == "embedded batteries":
        warning += " Filtered by the Embedded Battery Site marker in the notes."
    meta.update(total_count=total, inventory_count=count, offset=args.offset, returned=len(page),
                next_offset=end if end < total else None, paging_finished=end == total,
                partial=bool(coverage) or len(page) < total, warning=warning, attribution=f"© State of New South Wales through the NSW Environment Protection Authority {updated.year}")
    if args.format == "geojson":
        page = [dict(type="Feature", properties=a, geometry=dict(type="Point",
                coordinates=[a["longitude"], a["latitude"]])) for a in page]
    return page, meta


def display(rows, meta):
    print(f"{meta['attribution']} | {URL}\nRetrieved {meta['retrieved_at']} | updated {meta['latest_data']}\n{meta['warning']}")
    print(f"{len(rows)} of {meta['total_count']} matches | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    for r in rows:
        print(f"{r['name']} | {r['council']} | {r['longitude']}, {r['latitude']} (lon, lat)")
        for warning in r["warnings"]:
            print("Warning:", warning)
        print(r["site_notes"] or "Hours and site notes unknown")
        if r["directions_url"]:
            print("EPA directions link:", r["directions_url"])
        print("Listed household items: " + ", ".join(r["household_items"]))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if args.format == "geojson":
        print(json.dumps(geojson_envelope(rows, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
