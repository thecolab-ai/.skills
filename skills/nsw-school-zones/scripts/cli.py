#!/usr/bin/env python3
"""Find NSW public school intake polygons and published future changes by grade."""
import argparse
import html
import io
import json
import re
import struct
import sys
import unicodedata
import zipfile
import zlib
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "NSW Department of Education"
HOST = "data.nsw.gov.au"
ROOT = "https://data.nsw.gov.au/data/"
DATASET = "8b1e8161-7252-43d9-81ed-6311569cb1d7"
API = ROOT + "api/3/action/package_show?id=" + DATASET
ZIP = ROOT + "dataset/" + DATASET + "/resource/32d6f502-ddb1-45d9-b114-5e34ddfd33ac/download/catchments.zip"
LICENCE = "Creative Commons Attribution"
LAYERS = ("primary", "secondary", "future")
GRADES = ["KINDERGART", *(f"YEAR{i}" for i in range(1, 13))]
NOTICE = ("Snapshot only. Future records show the published year for this grade, not complete future coverage. "
          "Missing matches mean unknown. GDA94 to WGS84 is approximate (3 m), boundary decisions are uncertain. "
          "No enrolment guarantee. Check School Finder for the nightly map.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def grade_arg(value):
    text = unicodedata.normalize("NFKD", html.unescape(value))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = text.strip().strip("\"'‘’“”").strip().casefold()
    if text in ("kindergarten", "kindy"):
        return "k"
    # Allow a joining dash in Year–9 without discarding signs or joining digits.
    return re.sub(r"^(year|yr)(?:[-\u2010-\u2015])?\s*(?=[0-9])", "", text)


def catalogue(data, today):
    item = data["result"]
    resource, = item["resources"]
    stamp = date.fromisoformat(item["temporal_coverage_to"])
    size = resource["size"]
    if (data["success"] is not True or item["id"] != DATASET or item["license_id"] != "cc-by"
            or resource["url"] != ZIP or resource["format"].lower() != "zip"
            or datetime.fromisoformat(resource["last_modified"]).date() != stamp
            or stamp > today or not 0 < size <= 20_000_000):
        raise ValueError("unexpected, future or stale NSW catalogue record")
    return stamp, size


def attributes(body, future):
    """Read the fixed dBASE schema in order, preserving duplicate school IDs."""
    count, start, width = struct.unpack_from("<IHH", body, 4)
    fields = [("USE_ID", "C", 8), ("CATCH_TYPE", "C", 20), ("USE_DESC", "C", 50), ("ADD_DATE", "C", 20)]
    fields.extend((name, "N" if future else "C", 6 if future else 1) for name in GRADES)
    fields.append(("PRIORITY", "C", 20 if future else 1))
    if (start != len(fields) * 32 + 33 or width != 1 + sum(f[2] for f in fields)
            or len(body) != start + width * count + 1 or body[-1] != 26 or body[start - 1] != 13):
        raise ValueError("invalid or truncated school attribute table")
    for pos, (key, kind, length) in zip(range(32, start - 1, 32), fields, strict=True):
        if (body[pos:pos + 11].rstrip(b"\0").decode() != key or body[pos + 11] != ord(kind)
                or body[pos + 16] != length):
            raise ValueError("changed intake column " + key)
    for pos in range(start, start + count * width, width):
        row = {"active": body[pos] == 32}
        pos += 1
        for key, _, length in fields:
            row[key] = body[pos:pos + length].decode("ascii", errors="replace").strip()
            pos += length
        yield row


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


def edge_hits(ring, box):
    """Clip each segment against the box, including contact at corners."""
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
    return False


def polygons(record):
    """Read Esri type 5 in GDA94. EPSG operation 1150 uses a null shift."""
    kind, west, south, east, north, parts, count = struct.unpack_from("<I4dII", record)
    if (kind != 5 or not 0 < parts <= count // 4 or len(record) != 44 + 4 * parts + 16 * count
            or not (140 < west < east < 160 and -38 < south < north < -27)):
        raise ValueError("unexpected polygon data")
    offsets = [*struct.unpack_from(f"<{parts}I", record, 44), count]
    points = list(struct.iter_unpack("<dd", record[44 + 4 * parts:]))
    if offsets[0] or not all(west <= x <= east and south <= y <= north for x, y in points):
        raise ValueError("polygon outside its declared bounds")
    shells, holes = [], []
    for a, b in zip(offsets, offsets[1:]):
        ring = points[a:b]
        if len(ring) < 4 or ring[0] != ring[-1]:
            raise ValueError("incomplete polygon ring")
        # Translate relative to the record bounds for small rings. Esri exteriors run clockwise.
        area = sum((x - west) * (v - south) - (u - west) * (y - south)
                   for (x, y), (u, v) in zip(ring, ring[1:]))
        if not area:
            raise ValueError("degenerate zone ring")
        ring.reverse()
        if area < 0:
            shells.append([ring])
        else:
            holes.append(ring)
    for hole in holes:
        shell, = [s for s in shells if point_in_ring(s[0], *hole[0]) == "inside"]
        shell.append(hole)
    return shells


def relation(shape, point, box):
    if box and any(edge_hits(ring, box) for ring in shape):
        return "intersects"
    origin = box[:2] if box else point
    hits = [point_in_ring(ring, *origin) for ring in shape]
    if "boundary" in hits:
        return "intersects" if box else "boundary"
    if hits[0] and not any(hits[1:]):
        return "intersects" if box else "inside"
    return None


def records(z, layer):
    base = "catchments_" + layer
    if b'GEOGCS["GCS_GDA_1994"' not in z.read(base + ".prj") or b'["EPSG",4283]' not in z.read(base + ".prj"):
        raise ValueError("unexpected coordinate system")
    shp, shx = (z.read(base + ext) for ext in (".shp", ".shx"))
    for data in (shp, shx):
        if (len(data) < 100 or struct.unpack_from(">I", data)[0] != 9994 or struct.unpack_from("<II", data, 28) != (1000, 5)
                or struct.unpack_from(">I", data, 24)[0] * 2 != len(data)):
            raise ValueError("invalid shapefile header")
    index = struct.iter_unpack(">II", shx[100:])
    rows = attributes(z.read(base + ".dbf"), layer == "future")
    pos = 100
    for i, ((offset, words), row) in enumerate(zip(index, rows, strict=True), 1):
        if 2 * offset != pos or struct.unpack_from(">II", shp, pos) != (i, words):
            raise ValueError("school and polygon indices disagree")
        end = pos + 8 + 2 * words
        yield i, row, shp[pos + 8:end]
        pos = end
    if pos != len(shp):
        raise ValueError("incomplete polygon index")


def grade_values(row, layer, year):
    if (not row["active"] or any("\ufffd" in row[key] for key in row if key != "active")
            or not re.fullmatch(r"[0-9]{4}", row["USE_ID"]) or not row["USE_DESC"] or not row["CATCH_TYPE"]):
        raise ValueError("invalid school or catchment")
    if row["ADD_DATE"]:
        datetime.strptime(row["ADD_DATE"], "%Y%m%d")
    flags = [row[key] for key in GRADES]
    if layer == "future":
        if not all(x == "0" or (re.fullmatch(r"20\d\d", x) and int(x) > year) for x in flags):
            raise ValueError("invalid future year")
    elif set(flags) - {"Y", "N"}:
        raise ValueError("unknown grade flag")
    return {str(i) if i else "K": value for i, value in enumerate(flags)}


def matches(body, grade, point, box, stamp, skipped=None):
    if skipped is None:
        skipped = []
    found, totals = [], {}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        expected = {"catchments_" + layer + ext for layer in LAYERS for ext in (".shp", ".shx", ".dbf", ".prj")}
        expected.add("catchment_sf_info.json")
        if (set(z.namelist()) != expected or len(z.namelist()) != len(expected)
                or sum(item.file_size for item in z.infolist()) > 40_000_000):
            raise ValueError("unexpected or incomplete catchment archive")
        year = json.loads(z.read("catchment_sf_info.json"))["current_enrolment_year"]
        if type(year) is not int or year != stamp.year:
            raise ValueError("enrolment year and coverage date disagree")
        for layer in LAYERS:
            totals[layer] = 0
            for i, row, record in records(z, layer):
                totals[layer] += 1
                try:
                    values = grade_values(row, layer, year)
                    shapes = polygons(record)
                except (ValueError, struct.error):
                    skipped.append(f"{layer} record {i} {row['USE_ID']} {row['USE_DESC']}".strip())
                    continue
                flag = row[GRADES[grade]]
                if flag in ("0", "N"):
                    continue
                hits = {relation(s, point, box) for s in shapes} - {None}
                if hits:
                    props = dict(layer=layer, record=i, school_id=row["USE_ID"], name=row["USE_DESC"],
                                 catchment_type=row["CATCH_TYPE"], grade_field=GRADES[grade], grade_value=flag,
                                 grade_values=values, priority=row["PRIORITY"] or None, add_date=row["ADD_DATE"] or None,
                                 relation="boundary" if "boundary" in hits else hits.pop())
                    found.append(dict(type="Feature", properties=props,
                                      geometry=dict(type="MultiPolygon", coordinates=shapes)))
    if not found and skipped:
        raise ValueError(f"No verified match. Skipped {len(skipped)} records: " + ", ".join(skipped))
    if not found and any(totals.values()):
        raise InvalidInput("no mapped record for this grade and location, coverage unknown")
    if len(found) > 50:
        raise InvalidInput(f"{len(found)} matches exceed 50, use a smaller box")
    return found, totals, year


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("grade", metavar="GRADE", type=grade_arg, help="K, Kindergarten or Year 1 to 12",
                        choices=["k", *map(str, range(1, 13))])
    parser.add_argument("--point", type=float, nargs=2, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(API, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if bool(args.point) == bool(args.bbox):
            raise InvalidInput("supply one of --point LON LAT or --bbox")
        if args.point and not (140 < args.point[0] < 160 and -38 < args.point[1] < -27):
            raise InvalidInput("expected longitude then latitude near NSW")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        raw, _, final = nzfetch.fetch_bytes(API, allowed_hosts={HOST}, timeout=15, max_bytes=500_000,
                                            accept="application/json,*/*", expect_json=True)
        target = urlsplit(final)
        if (target.scheme != "https" or target.hostname != HOST or target.path.rstrip("/") != urlsplit(API).path
                or parse_qs(target.query, keep_blank_values=True) != {"id": [DATASET]}):
            raise ValueError("NSW catalogue redirect changed dataset")
        data = json.loads(raw)
        stamp, size = catalogue(data, today)
        meta = provenance(ZIP, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
        body, _, final = nzfetch.fetch_bytes(ZIP, allowed_hosts={HOST}, timeout=25, max_bytes=20_000_000)
        target = urlsplit(final)
        if (target.scheme != "https" or target.hostname != HOST or target.path.rstrip("/") != urlsplit(ZIP).path
                or target.query not in ("", "download=1") or len(body) != size):
            raise ValueError("archive changed or incomplete")
        grade = 0 if args.grade == "k" else int(args.grade)
        skipped = []
        found, totals, year = matches(body, grade, args.point, args.bbox, stamp, skipped)
        stale = (today - stamp).days > 45 or year < today.year
        meta.update(catalogue_url=API, grade=args.grade, snapshot_enrolment_year=year,
                    layer_counts=totals, total=len(found), returned=len(found), paging_complete=True,
                    stale=stale, warning=("Stale monthly extract. " if stale else "") + NOTICE)
        meta.update(skipped_count=len(skipped), skipped_records=skipped)
        if skipped:
            meta["partial"] = True
            meta["warning"] += f" Skipped {len(skipped)} records: " + ", ".join(skipped)
        empty = [name for name, count in totals.items() if not count]
        if empty:
            meta["partial"] = True
            meta["warning"] = ("No zones listed in " + ", ".join(empty) + ". Coverage unknown. "
                               + meta["warning"])
        if args.format == "geojson":
            return geojson_envelope(found, meta)
        return result_envelope([f["properties"] for f in found], meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "missing Australia/Sydney zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, struct.error, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify NSW school zones: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
