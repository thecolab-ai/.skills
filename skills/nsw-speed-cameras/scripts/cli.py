#!/usr/bin/env python3
"""Read NSW fixed and red-light speed camera listings and published map omissions."""
import unicodedata
import argparse
import csv
import html
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "govmapbox-static.prod.cds.transport.nsw.gov.au"
BASE = f"https://{HOST}/safer-roads-map/"
CSV = BASE + "speed_cameras_data.csv"
GEO = BASE + "speed_cameras_data.geojson"
PAGE = "https://www.transport.nsw.gov.au/roadsafety/topics-tips/speeding/enforcement-cameras/speed-camera-locations-map"
OWNER = "© State of New South Wales (Transport for NSW)"
LICENCE = "CC BY 4.0"
WARNING = ("Snapshot date unknown. Listings may be stale or incomplete. No mobile operations or live "
           "enforcement information. Tunnel lines represent routes. Box and council filters omit unmapped notices.")
COLUMNS = ["speedCameraRoadName", "syndicatedContent:syndicatedSummary", "objectPublicID", "speedCameraType",
           "schoolZone", "tunnel", "objectAddress:AddressSuburb", "objectLGA", "objectMapSettings:routeSnap",
           "objectLocation:geoLocation:latitude", "objectLocation:geoLocation:longitude", "objectLocation:pathWaypointData"]
TYPES = {"fixed": "Fixed speed camera", "red-light": "Red-light speed camera"}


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


def require(ok):
    if not ok:
        raise ValueError("inconsistent camera listings or changed map")


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST, "www.transport.nsw.gov.au"},
                              timeout=16, max_bytes=2_000_000, same_page=True).lstrip("\ufeff")


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def notices(page):
    require(BASE + "map/speed-cameras.html" in page and "</html>" in page and "\ufffd" not in page)
    empty_page.no_next_page(page)
    section, = re.findall(r"Our interactive map shows the locations of fixed speed cameras and red-light speed cameras in NSW\.(.*?)<iframe", page, re.S)
    if not clean(section):
        return []
    require("not shown" in clean(section) and section.count("<table") == section.count("</table>") == 1)
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", section, re.S)
    require(len(records) > 1 and len(records) == section.count("<tr") == section.count("</tr>"))
    cells = [[clean(v) for v in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in records]
    require(cells[0] == ["PROGRAM", "SUBURB", "ROAD", "COMMENT"])
    rows = []
    for kind, suburb, road, comment in cells[1:]:
        require(kind in TYPES.values() and road and suburb)
        rows.append(dict(id=None, road=road, type=kind, suburb=suburb, council=None, school_zone=None,
                         tunnel=None, note=comment or None, geometry=None, mapped=False))
    return rows


def lines(geom):
    coords = geom["coordinates"]
    if geom["type"] == "Point":
        return [[coords]]
    if geom["type"] == "LineString":
        return [coords]
    require(geom["type"] == "MultiLineString")
    return coords


def listings(raw, collection):
    require(collection["type"] == "FeatureCollection" and isinstance(collection["features"], list) and not collection.get("next")
            and "error" not in collection and "errors" not in collection
            and not collection.get("exceededTransferLimit") and "\ufffd" not in raw)
    geometries = {}
    for feature in collection["features"]:
        key = str(feature["properties"]["objectPublicID"])
        require(feature["type"] == "Feature" and key.isdigit() and key not in geometries)
        geom = feature["geometry"]
        paths = lines(geom)
        require(paths)
        for path in paths:
            require(len(path) >= (1 if geom["type"] == "Point" else 2))
            for x, y in path:
                require(type(x) in (float, int) and type(y) in (float, int) and 140 < x < 154 and -38 < y < -27)
        geometries[key] = dict(type=geom["type"], coordinates=geom["coordinates"])
    reader = csv.reader(io.StringIO(raw), strict=True)
    require(next(reader, None) == COLUMNS)
    rows = []
    for entry in reader:
        road, note, key, kind, school, tunnel, suburb, council, _, lat, lon, _ = [s.strip() for s in entry]
        require(key in geometries and road and suburb and council and kind in TYPES.values())
        require(school in ("TRUE", "FALSE") and tunnel in ("TRUE", "FALSE"))
        geom = geometries.pop(key)
        if geom["type"] == "Point":
            x, y = geom["coordinates"]
            require(abs(float(lon) - x) < 0.00001 and abs(float(lat) - y) < 0.00001)
        else:
            require(tunnel == "TRUE" and not lat and not lon)
        rows.append(dict(id=key, road=road, note=note or None, type=kind, school_zone=school == "TRUE",
                         tunnel=tunnel == "TRUE", suburb=suburb, council=council, geometry=geom, mapped=True))
    require(not geometries)
    return rows


def intersects(geometry, box):
    if not geometry:
        return False
    west, south, east, north = box
    for path in lines(geometry):
        if any(west <= x <= east and south <= y <= north for x, y in path):
            return True
        # Clip each straight segment to the two coordinate intervals.
        for (x, y), (xx, yy) in zip(path, path[1:]):
            lo, hi = 0.0, 1.0
            for origin, delta, low, high in ((x, xx - x, west, east), (y, yy - y, south, north)):
                if not delta:
                    if not low <= origin <= high:
                        break
                else:
                    a, b = sorted(((low - origin) / delta, (high - origin) / delta))
                    lo, hi = max(lo, a), min(hi, b)
            else:
                if lo <= hi:
                    return True
    return False


def lookup(args):
    if any(v is not None and not plain(v) for v in (args.road, args.suburb, args.council)):
        raise Invalid("supply nonblank filters")
    extra = notices(fetch(PAGE))
    rows = listings(fetch(CSV), json.loads(fetch(GEO))) + extra
    selected = []
    for r in rows:
        if args.kind and TYPES[args.kind] != r["type"]:
            continue
        if args.road and plain(args.road) not in plain(r["road"]):
            continue
        if any(value and plain(value) not in [plain(v) for v in (r[k] or "").split(",")]
               for k, value in (("suburb", args.suburb), ("council", args.council))):
            continue
        if args.bbox and not intersects(r["geometry"], args.bbox):
            continue
        selected.append(r)
    if rows and not selected:
        raise Invalid("no matching published locations, coverage unknown. " + WARNING)
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    meta.update(csv_url=CSV, geometry_url=GEO, data_date=None, total=len(rows), unmapped=len(extra),
                returned=len(selected), paging_complete=True, partial=True, warning=WARNING,
                coordinates="WGS84 longitude, latitude in degrees")
    if not rows:
        meta["warning"] += " No cameras are listed. Whether any camera operates is unknown."
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", geometry=r["geometry"],
                                      properties={k: v for k, v in r.items() if k != "geometry"})
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def display(result):
    m = result["meta"]
    print(OWNER, LICENCE, PAGE, "| retrieved", m["retrieved_at"])
    print(m["returned"], "matches of", m["total"], "listings including", m["unmapped"], "unmapped in source")
    print(m["warning"])
    for r in result["results"]:
        geom = r["geometry"]
        location = "unmapped"
        if geom:
            location = "WGS84 " + str(geom["coordinates"]) if geom["type"] == "Point" else geom["type"]
        print(r["id"] or "notice", r["type"], r["road"], r["suburb"], r["council"] or "council unknown",
              location, r["note"] or "", sep=" | ")
        if r["mapped"]:
            print("School zone:", r["school_zone"], "| Tunnel:", r["tunnel"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road")
    parser.add_argument("--suburb")
    parser.add_argument("--council")
    parser.add_argument("--kind", choices=list(TYPES))
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, csv.Error, KeyError, TypeError, AttributeError, OverflowError, OSError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = "network error: " if code in (4, 5) else "Cannot confirm NSW camera listings: "
        data = error_envelope(code, prefix + str(exc), provenance(PAGE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
