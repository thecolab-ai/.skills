#!/usr/bin/env python3
"""Read FRNSW station locations from GeoRSS and match them to the Station Index."""
import argparse
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# HTML rel is a space-separated list of link types.
PAGING_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|\shref\s*=\s*["']?[^"'<>?#\s]*\?(?:[^"'<>#\s]*&(?:amp;)?)?page=\d""", re.I,
)

SOURCE = "https://www.fire.nsw.gov.au/feeds/stations-georss.php"
PAGE = "https://www.fire.nsw.gov.au/contact/contact-details/locations/station-index"
PUBLISHER = "Fire and Rescue NSW"
LICENCE = "Crown copyright. Personal, in-house or non-commercial reproduction with attribution."
NOTICE = ("Dated FRNSW address snapshot, possibly outdated. Index update date unknown. "
          "Roster is a category only. Current staffing, access and availability unknown. Excludes RFS.")
GEO = "{http://www.w3.org/2003/01/geo/wgs84_pos#}"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def station_name(value):
    # FRNSW uses both St. and St in names and addresses.
    return re.sub(r"\b(st|mt)\.(?=\s|$)", r"\1", plain(value))


def matches_name(fragment, name):
    # Preserve literal fragments even if they start inside an abbreviation.
    if plain(fragment) in plain(name):
        return True
    query = station_name(fragment)
    if re.search(r"\b(st|mt)\.$", plain(fragment)):
        # A query for "St." must not match the "St" in every "Station".
        return bool(re.search(r"\b" + re.escape(query) + r"\b", station_name(name)))
    return query in station_name(name)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_index(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I)
    table, = re.findall(r'<table id="stationTable"[^>]*>.*?</table>', page, re.S)
    header, *rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    hidden = re.compile(r"""\shidden\b|aria-hidden\s*=\s*['"]?true\b|display\s*:\s*none"""
                        r"|visibility\s*:\s*(?:hidden|collapse)|<(?:del|s|strike)\b|line-through", re.I)
    if ("</html>" not in page or PAGING_LINK.search(page)
            or not rows or table.count("<tr") != len(rows) + 1
            or hidden.search(re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)) or hidden.search(header)
            or re.findall(r"<button[^>]*>([^<]+)</button>", header) != ["Num", "Name", "Zone", "Roster"]):
        raise ValueError("Incomplete or changed FRNSW index")
    index, seen = {}, set()
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if not cells or not re.fullmatch("[0-9]{3}", cells[0].strip()):
            continue
        number = cells[0].strip()
        if number in seen:
            index.pop(number, None)  # Neither duplicate is trustworthy.
            continue
        seen.add(number)
        if (len(cells) != 4 or row.count("<td") != 4 or "�" in row
                or any(hidden.search(tag) for tag in re.findall(r"<[^>]+>", row))):
            continue
        _, link, zone, roster = cells
        match = re.fullmatch(r'<a href="([^"]+)">([^<]+)</a>', link)
        if (not match or not plain(match[2]) or match[1] != "https://www.fire.nsw.gov.au/contact/fire-station/" + number
                or not re.fullmatch("[A-Z]{2}[0-9]", zone) or roster not in ("Both", "Permanent", "Retained")):
            continue
        index[number] = dict(number=number, name=html.unescape(match[2]), zone=zone, roster=roster, station_url=match[1])
    return index, len(rows)


def field(node, tag):
    child, = node.findall(tag)
    if len(child) or "�" in (child.text or "") or not (child.text or "").strip():
        raise ValueError(f"Missing station field {tag}")
    return child.text.strip()


def combine(xml, index, count, now):
    if "<!" in xml:
        raise ValueError("Unexpected GeoRSS markup")
    channel, = ET.fromstring(xml).findall("channel")
    items = channel.findall("item")
    if (field(channel, "title") != "Fire and Rescue NSW Fire Stations" or len(items) != count
            or channel.findall(".//*[@rel='next']")):
        raise ValueError("Incomplete GeoRSS or station counts disagree")
    stamp = field(channel, "pubDate")
    published = parsedate_to_datetime(stamp)
    if not published.tzinfo or published > now:
        raise ValueError("GeoRSS unzoned or future dated")
    # Match by unique number only. Feed and index are in different orders.
    titles = [(item.findtext("title") or "").strip() for item in items]
    numbers = [title.partition(",")[0].strip() for title in titles]
    duplicates = {n for n, total in Counter(numbers).items() if total > 1}
    missing = index.keys() - set(numbers)
    stations, skipped = [], []
    for pos, (item, number, title) in enumerate(zip(items, numbers, titles), 1):
        try:
            if number in duplicates or number not in index:
                raise ValueError("Missing or non-unique station number in directories")
            prefix, _, name = field(item, "title").partition(", ")
            if (prefix != number or station_name(name) != station_name(index[number]["name"])
                    or field(item, "pubDate") != stamp):
                raise ValueError("Station names or publication dates disagree")
            address = field(item, "description")
            lon, lat = float(field(item, GEO + "long")), float(field(item, GEO + "lat"))
            if not re.fullmatch(r"[^<>]+ NSW [0-9]{4}", address) or not (140 <= lon <= 160 and -38 <= lat <= -27):
                raise ValueError("Invalid address or point")
        except ValueError:
            label = title or f"GeoRSS item {pos}"
            if number not in index and len(missing) == 1:
                other = index[next(iter(missing))]
                label += f" (unmatched index entry {other['number']}, {other['name']})"
            skipped.append(label)
            continue
        stations.append(dict(index[number], address=address, postcode=address[-4:], longitude=lon, latitude=lat))
    return published.isoformat(), stations, skipped


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(args):
    if not any((args.name, args.postcode, args.number, args.bbox)) or (args.name is not None and not station_name(args.name)):
        raise InputError("Supply a station name, postcode, number or map box")
    if args.number is not None and not re.fullmatch("[0-9]{1,3}", args.number):
        raise InputError("Expected one to three digits for station number")
    if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InputError("Expected four digits for postcode")
    opts = dict(allowed_hosts={"www.fire.nsw.gov.au"}, timeout=12, max_bytes=700000)
    index, count = parse_index(fetch_text(PAGE, **opts))
    now = datetime.now(timezone.utc)
    update, rows, skipped = combine(fetch_text(SOURCE, **opts), index, count, now)
    selected = []
    for row in rows:
        if args.name and not matches_name(args.name, row["name"]):
            continue
        if args.postcode and args.postcode != row["postcode"]:
            continue
        if args.number and args.number.zfill(3) != row["number"]:
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        selected.append(row)
    stale = now - datetime.fromisoformat(update) > timedelta(days=366)
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=update)
    meta.update(feed_total=count, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                returned=len(selected), paging_complete=True, index_url=PAGE,
                warning=("GeoRSS over 366 days old. " if stale else "") + NOTICE, index_update_date=None, date_basis="GeoRSS publication with publisher offset",
                coordinate_system="WGS84 decimal degrees")
    if skipped:
        meta["warning"] += f" Partial directory. Skipped {len(skipped)}: " + " / ".join(skipped)
    if not selected:
        if skipped:
            return error_envelope(6, "Cannot verify a match. " + meta["warning"], meta)
        return error_envelope(2, "No matching FRNSW station in this snapshot. Other services are not covered.", meta)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r, "geometry": {
            "type": "Point", "coordinates": [r["longitude"], r["latitude"]]}} for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="part of station name")
    parser.add_argument("--number", help="station number")
    parser.add_argument("--postcode", help="station address postcode")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or "--format=json" in argv or "--format=geojson" in argv or any(
        pair in (("--format", "geojson"), ("--format", "json")) for pair in zip(argv, argv[1:]))
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, OverflowError, ET.ParseError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "Check FRNSW directory: " if code == 6 else "") + str(exc)
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"Fire and Rescue NSW | GeoRSS {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['feed_total']} stations | WGS84 decimal degrees")
        print(meta["warning"], SOURCE, PAGE, LICENCE, sep="\n")
        for r in payload["results"]:
            print(r["number"], r["name"], r["address"], r["zone"], r["roster"],
                  f"lon {r['longitude']} lat {r['latitude']}", r["station_url"], sep=" | ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
