#!/usr/bin/env python3
"""Look up Victorian school zone polygons for family enrolment enquiries."""
import argparse
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

CATALOGUE = "https://discover.data.vic.gov.au/dataset/victorian-government-school-zones-"
OWNER = "Victorian Department of Education"
NOTICE = ("For families seeking government school enrolment only. No property decisions. "
          "Polygon matches do not establish eligibility. Verify boundaries with the department.")
EXTRAS = {"Standalone_singlesex": {"7 to 12"}, "Standalone_juniorsec": {"7 to 9"},
          "Standalone_seniorsec": {"10 to 12", "11 to 12"}}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def source(page, year, today):
    if (f"<title>Victorian Government School Zones {year} - Dataset - DataVic</title>" not in page
            or "</html>" not in page or "creativecommons.org/licenses/by/4.0/" not in page):
        raise ValueError("unrecognised catalogue or licence")
    updated, = re.findall(r'property="dct:updated">\s*([0-9/]+)\s*</td>', page)
    day = datetime.strptime(updated, "%d/%m/%Y").date()
    if day > today:
        raise ValueError("future catalogue date")
    url, = re.findall(r'href="([^"]+\.zip)"', page)
    if not re.fullmatch(r"https://content\.vic\.gov\.au/sites/default/files/\d{4}-\d{2}/"
                        rf"[\w-]*School_Zones_{year}_[\w-]+\.zip", url):
        raise ValueError("unexpected archive link")
    return url, day.isoformat()


def point_in_ring(ring, x, y):
    """Horizontal ray crossing, keeping edge hits distinct."""
    inside = False
    for (a, b), (c, d) in zip(ring, ring[1:]):
        if min(b, d) <= y <= max(b, d) and min(a, c) <= x <= max(a, c):
            if abs((x - a) * (d - b) - (y - b) * (c - a)) < 1e-14:
                return "boundary"
        if (b > y) != (d > y) and x < a + (y - b) * (c - a) / (d - b):
            inside = not inside
    return "inside" if inside else None


def intersects(ring, box):
    """Clip each segment against the box, then test for a box wholly inside."""
    west, south, east, north = box
    for (x, y), (a, b) in zip(ring, ring[1:]):
        lo, hi = 0, 1
        for start, end, lower, upper in ((x, a, west, east), (y, b, south, north)):
            if start == end:
                if not lower <= start <= upper:
                    break
            else:
                u, v = (lower - start) / (end - start), (upper - start) / (end - start)
                lo, hi = max(lo, min(u, v)), min(hi, max(u, v))
                if lo > hi:
                    break
        else:
            return True
    return bool(point_in_ring(ring, west, south))


def polygon(feature, year, levels):
    props, geom = feature["properties"], feature["geometry"]
    if (feature["type"] != "Feature" or geom["type"] != "Polygon"
            or str(props["Boundary_Year"]) != year or props["Year_Level"] not in levels
            or type(props["ENTITY_CODE"]) is not int or props["ENTITY_CODE"] <= 0
            or not all(isinstance(props[k], str) and props[k].strip() for k in ("School_Name", "Campus_Name"))):
        raise ValueError("invalid zone fields, year or grade")
    ring, = geom["coordinates"]
    if len(ring) < 4 or ring[0] != ring[-1]:
        raise ValueError("expected a closed polygon")
    for x, y in ring:
        if not (140 < x < 151 and -40 < y < -33):
            raise ValueError("invalid Victoria coordinates")
    return props, ring


def matches(body, year, grade, point, box):
    primary = "Primary_Integrated"
    names = {primary, *(f"Secondary_Integrated_Year{i}" for i in range(7, 13)), *EXTRAS}
    expected = {f"{name}_{year}.geojson" for name in names}
    layers = {primary: {"P6"}} if grade <= 6 else {f"Secondary_Integrated_Year{grade}": {str(grade)}, **EXTRAS}
    found, total = [], 0
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.namelist()
        if (len(files) != len(set(files)) or {f for f in files if f.lower().endswith(".geojson")} != expected
                or sum(i.file_size for i in archive.infolist()) > 60_000_000):
            raise ValueError("unexpected zone archive contents")
        for layer, levels in layers.items():
            name = f"{layer}_{year}"
            data = json.loads(archive.read(name + ".geojson"))
            if (data["name"] != name or data["type"] != "FeatureCollection" or not data["features"]
                    or data["crs"]["properties"]["name"] != "urn:ogc:def:crs:OGC:1.3:CRS84"):
                raise ValueError("missing zones or unexpected coordinate reference system")
            for feature in data["features"]:
                props, ring = polygon(feature, year, levels)
                if layer in EXTRAS:
                    first, last = map(int, props["Year_Level"].split(" to "))
                    if not first <= grade <= last:
                        continue
                total += 1
                relation = point_in_ring(ring, *point) if point else ("intersects" if intersects(ring, box) else None)
                if relation:
                    found.append({**feature, "properties": dict(props, layer=layer, relation=relation)})
    if not found:
        raise InvalidInput("no mapped zone found for this location and grade, coverage unknown")
    return found, total


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", metavar="YEAR", help="2026 or 2027", choices=("2026", "2027"))
    parser.add_argument("grade", metavar="GRADE", help="prep or 1 to 12", choices=["prep", *map(str, range(1, 13))])
    parser.add_argument("--point", type=float, nargs=2, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(CATALOGUE + "2027", OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if bool(args.point) == bool(args.bbox):
            raise InvalidInput("choose one of --point LON LAT or --bbox")
        if args.point and not (140 < args.point[0] < 151 and -40 < args.point[1] < -33):
            raise InvalidInput("expected longitude then latitude near Victoria")
        today = datetime.now(ZoneInfo("Australia/Melbourne")).date()
        if int(args.year) < today.year:
            raise InvalidInput("school year has passed")
        page_url = CATALOGUE + args.year
        meta = provenance(page_url, OWNER, licence="CC BY 4.0")
        page = nzfetch.fetch_text(page_url, allowed_hosts={"discover.data.vic.gov.au"}, timeout=12, max_bytes=500_000)
        url, updated = source(page, args.year, today)
        meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=args.year)
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"content.vic.gov.au"}, timeout=25,
                                             max_bytes=18_000_000)
        if final != url:
            raise ValueError("unexpected archive redirect")
        grade = 0 if args.grade == "prep" else int(args.grade)
        found, total = matches(body, args.year, grade, args.point, args.bbox)
        meta.update(catalogue_url=page_url, catalogue_updated=updated, grade=args.grade, complete=True,
                    total=total, returned=len(found), notice=NOTICE)
        if args.format == "geojson":
            return geojson_envelope(found, meta)
        return result_envelope([f["properties"] for f in found], meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "missing Australia/Melbourne zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify school zones: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
