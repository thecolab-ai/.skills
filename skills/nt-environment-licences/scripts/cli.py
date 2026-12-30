#!/usr/bin/env python3
"""Read NT environmental licence site and discharge point exports."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import unescape
import io
import json
import math
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import re
import struct
import sys
import zipfile
import zlib

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Northern Territory Government"
LICENCE = ("CC BY 4.0. Supplied by the Department of Lands, Planning and Environment. "
           "Copyright Northern Territory Government.")
LAYERS = {
    "sites": ("https://data.nt.gov.au/dataset/environment-protection-licenced-sites",
              "Licences_EnvironmentProtection.zip", "EPL_sites", "ACTIVITY"),
    "discharges": ("https://data.nt.gov.au/dataset/waste-discharge-site-locations-for-environment-protection-licences-and-waste-discharge-licences",
                   "Licences_WasteDischargeSites.zip", "Waste_Discharge_Sites", "DISTYPE"),
}
NOTICE = ("Indicative mapped records only. Multiple points can share a licence. The export date is not a "
          "licence or site update date. Mapped status can lag changes and does not establish approval, "
          "compliance or actual discharge. Published links may be outdated. WGS84 positions approximate.")
ACST = timezone(timedelta(hours=9, minutes=30))
PAGE = 25


class Invalid(Exception):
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


def licence_id(value):
    # Unlike names, identifiers can contain significant punctuation.
    text = unicodedata.normalize("NFD", value.strip().strip("\"'‘’“”").strip())
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return re.sub(r"^(epl|epa|wdl)(?:\s*[-\u2010-\u2015\u2212])?\s*([0-9]+)$", r"\1\2", text)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def download(layer):
    url, filename, _, _ = LAYERS[layer]
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["data.nt.gov.au"], timeout=15, max_bytes=300_000)
    if final.partition("#")[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    require("</html>" in page and not re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            and 'rel="dc:rights">Creative Commons Attribution</a>' in page,
            "Changed catalogue or licence")
    link, = [unescape(h) for h in re.findall(r'href="([^"]+)"', page) if filename in h]
    require(re.fullmatch(r"https://ftp-dlrm\.nt\.gov\.au/main\.html\?download&weblink=[a-f0-9]{32}"
                         r"&realfilename=" + re.escape(filename), link), "Unexpected package link")
    raw, _, final = nzfetch.fetch_bytes(link, allowed_hosts=["ftp-dlrm.nt.gov.au"], timeout=20, max_bytes=1_000_000)
    expected, actual = urlsplit(link), urlsplit(final)
    params = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc.lower()
            or actual.path != expected.path or sorted(parse_qsl(actual.query, keep_blank_values=True)) != params):
        raise ValueError("Unexpected download redirect")
    return raw


def unpack(raw, base, today):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(len(set(z.namelist())) == len(z.namelist()) and
                sum(e.file_size for e in z.infolist()) < 4_000_000, "Duplicate or oversize archive members")
        require(z.read(base + ".cpg").strip() == b"UTF-8"
                and b'AUTHORITY["EPSG",4283]' in z.read(base + ".prj"), "Changed encoding or CRS")
        dbf, shp = z.read(base + ".dbf"), z.read(base + ".shp")
    require(len(dbf) > 32 and dbf[0] == 3, "Missing DBF header")
    stamp = date(1900 + dbf[1], dbf[2], dbf[3])
    require(stamp <= today, "Future DBF export date")
    count, start, size = struct.unpack_from("<IHH", dbf, 4)
    require(start >= 65 and start % 32 == 1 and len(dbf) == start + count*size + 1
            and dbf[start-1] == 13 and dbf[-1] == 26, "Incomplete DBF records")
    require(len(shp) == 100 + 28*count and struct.unpack_from(">I", shp)[0] == 9994
            and struct.unpack_from(">I", shp, 24)[0]*2 == len(shp)
            and struct.unpack_from("<II", shp, 28) == (1000, 1), "Inconsistent point geometry count or type")
    columns = {}
    offset = 1
    for pos in range(32, start-1, 32):
        key = dbf[pos:pos+11].split(b"\0")[0].decode("ascii")
        width = dbf[pos+16]
        require(key and width and key not in columns, "Invalid DBF descriptor")
        columns[key] = slice(offset, offset+width)
        offset += width
    require(offset == size, "Changed DBF record size")
    return stamp, columns, [dbf[i:i+size] for i in range(start, len(dbf)-1, size)], shp


def position(values, shp, index):
    offset = 100 + index * 28
    if struct.unpack_from(">II", shp, offset) != (index+1, 10):
        raise ValueError("Unexpected geometry index")
    kind, lon, lat = struct.unpack_from("<Idd", shp, offset+8)
    if kind != 1 or not (128 < lon < 139 and -27 < lat < -9):
        raise ValueError("Missing or implausible NT point")
    if not all(math.isclose(float(values[key]), coord, abs_tol=0.000001) for key, coord in
               (("LONGITUDE", lon), ("LATITUDE", lat))):
        raise ValueError("Map and attribute coordinates disagree")
    # EPSG:1150 uses zero translations for approximate GDA94 to WGS84 mapping.
    return lon, lat


def parse(raw, layer, today):
    _, _, base, field = LAYERS[layer]
    stamp, columns, records, shp = unpack(raw, base, today)
    needed = {"OBJECTID", "STATUS", "LICNO", "LICENSEE", field, "LICDOCSURL", "LATITUDE", "LONGITUDE"}
    if layer == "discharges":
        needed.update(("LICTYPE", "DISPTID"))
    require(needed <= columns.keys(), "Missing DBF columns")
    ids = Counter(r[columns["OBJECTID"]].strip() for r in records)
    rows, skipped, unmapped, unreadable_parcels = [], [], [], []
    for i, record in enumerate(records):
        key = record[columns["OBJECTID"]].strip()
        try:
            require(record[:1] == b" " and key.isdigit() and ids[key] == 1, "Deleted or duplicate/invalid object")
            v = {k: record[columns[k]].decode("utf-8").strip() for k in needed}
            require(all(v[k] and v[k].isprintable() for k in needed - {"LICDOCSURL", "LATITUDE", "LONGITUDE"}),
                    "Missing or unreadable licence field")
            link = v["LICDOCSURL"]
            if not re.fullmatch(r"https://ntepa\.nt\.gov\.au/[a-zA-Z0-9._,()/~-]+", link):
                link = None
        except ValueError as exc:
            skipped.append(dict(record=i+1, object_id=key.decode("ascii", "replace"), reason=str(exc)))
            continue
        parcel = record[columns["LAISKEY"]].decode("utf-8", "replace").strip() if "LAISKEY" in columns else ""
        if not parcel.isprintable() or "\ufffd" in parcel:
            unreadable_parcels.append(v["OBJECTID"])
            parcel = ""
        try:
            lon, lat = position(v, shp, i)
        except ValueError as exc:
            lon = lat = None
            unmapped.append(dict(object_id=v["OBJECTID"], licence=v["LICNO"], reason=str(exc)))
        rows.append(dict(object_id=v["OBJECTID"], licence=v["LICNO"], licensee=v["LICENSEE"],
                         mapped_status=v["STATUS"], activity=v[field], document_url=link,
                         licence_type=v.get("LICTYPE", "Environment Protection Licence"),
                         laiskey=parcel or None, discharge_point=v.get("DISPTID"), longitude=lon, latitude=lat))
    require(rows, "No readable licence records")
    return rows, skipped, unmapped, stamp, unreadable_parcels


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("layer", choices=LAYERS)
    parser.add_argument("--licence", help="exact source identifier")
    parser.add_argument("--licensee", help="name fragment")
    parser.add_argument("--activity", help="exact activity or discharge type")
    parser.add_argument("--status", help="exact mapped status")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true", help="return JSON")
    add_spatial_arguments(parser)
    meta = provenance(LAYERS["sites"][0], OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        url = LAYERS[args.layer][0]
        meta = provenance(url, OWNER, licence=LICENCE)
        exact = {"activity": args.activity, "mapped_status": args.status, "licence": args.licence}
        if (args.page <= 0 or (args.licensee is not None and not plain(args.licensee))
                or any(v is not None and not plain(v) for v in exact.values())):
            raise Invalid("Choose a positive page number and nonblank filters")
        raw = download(args.layer)
        today = datetime.now(ACST).date()
        points, skipped, unmapped, stamp, unreadable_parcels = parse(raw, args.layer, today)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
        meta.update(layer=args.layer, layer_count=len(points)+len(skipped), export_date=stamp.isoformat(),
                    partial=bool(skipped or unmapped or unreadable_parcels), unreadable_laiskey=unreadable_parcels,
                    skipped_count=len(skipped), skipped=skipped,
                    unmapped_count=len(unmapped), unmapped=unmapped, notice=NOTICE)
        for key in ("activity", "mapped_status"):
            options = sorted({r[key] for r in points})
            value = exact[key]
            labels = {plain(v) for v in options}
            if (args.layer == "discharges" and key == "activity" and plain(value) == "abattoir"
                    and "abattoir" not in labels and "abbatoir" in labels):
                exact[key] = "Abbatoir"
            elif value and plain(value) not in labels:
                if skipped:
                    raise ValueError("Unreadable records may match the filter")
                raise Invalid("Choose " + key + " from readable values: " + ", ".join(options))
        found = []
        for r in points:
            if args.bbox:
                west, south, east, north = args.bbox
                if r["longitude"] is None or not (west <= r["longitude"] <= east and south <= r["latitude"] <= north):
                    continue
            if plain(args.licensee) not in plain(r["licensee"]):
                continue
            if (not args.licence or licence_id(r["licence"]) == licence_id(args.licence)) and all(
                    not exact[k] or plain(r[k]) == plain(exact[k]) for k in ("activity", "mapped_status")):
                found.append(r)
        start = (args.page-1)*PAGE
        rows = found[start:start+PAGE]
        if not found and (skipped or (args.bbox and unmapped)):
            raise ValueError("Cannot exclude matches in unreadable or unmapped records")
        if not rows:
            raise Invalid("No matching records on this page among readable entries. Check filters, page and omissions.")
        more = start + len(rows) < len(found)
        meta.update(total=len(found), returned=len(rows), page=args.page, next_page=args.page+1 if more else None,
                    paging_complete=not more)
        if (today - stamp).days > 31:
            meta["notice"] = "DBF export over 31 days old. " + meta["notice"]
        if args.format == "geojson":
            features = []
            for row in rows:
                point = None if row["longitude"] is None else dict(
                    type="Point", coordinates=[row["longitude"], row["latitude"]])
                features.append(dict(type="Feature", id=row["object_id"], properties=row, geometry=point))
            return geojson_envelope(features, meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}", meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, struct.error) as exc:
        return error_envelope(6, f"Cannot verify environmental licence layer: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
