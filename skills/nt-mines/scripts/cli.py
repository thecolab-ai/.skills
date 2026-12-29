#!/usr/bin/env python3
"""Read the Northern Territory Geological Survey MINESITES map layer."""
import html
import re
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "geoscience.nt.gov.au"
URL = "https://geoscience.nt.gov.au/contents/prod/Downloads/Mineral_Deposits/MINESITES_kml.zip"
OWNER = "Northern Territory of Australia (Northern Territory Geological Survey)"
FIELDS = {"MODAT_ID", "NAME", "STATUS", "COM_MAJOR", "GEOLREGION", "MAP100", "MIN_METHOD"}
NOTICE = ("Approximate points in the MODAT mines subset. Includes proposed projects. Export date only, "
          "individual update dates unknown. Published status may lag operations. No site boundaries, "
          "tenure, approvals or access information. Commodity is the major commodity only.")
PAGE = 25
ACST = timezone(timedelta(hours=9, minutes=30))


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


def site_name(value, *, keep_brackets=False):
    # Project qualifiers such as "(Grants UG)" are part of the name.
    name = plain(value)
    if not keep_brackets:
        name = name.replace("(", " ").replace(")", " ")
    words = name.split()
    if words and words[0] in ("mt", "mt."):
        words[0] = "mount"
    return " ".join(words)


def commodity(value):
    label = plain(value)
    return "ree" if label in ("rare earth elements", "rare earths") else label


def point(mark):
    data, = mark.findall("{*}ExtendedData/{*}SchemaData")
    cells = data.findall("{*}SimpleData")
    attrs = {c.attrib["name"]: (c.text or "").strip() for c in cells}
    if len(cells) != len(attrs):
        raise ValueError("Duplicate field")
    coord, = mark.findall("{*}Point/{*}coordinates")
    lon, lat, _ = map(float, (coord.text or "").split(","))
    if not (128 < lon < 139 and -27 < lat < -9):
        raise ValueError("Unexpected point coordinates")
    if (not attrs["MODAT_ID"].isdecimal() or not attrs["NAME"] or not attrs["COM_MAJOR"]
            or not attrs["STATUS"] or attrs["NAME"] != mark.findtext("{*}name")):
        raise ValueError("Missing or inconsistent site data")
    return dict(modat_id=attrs["MODAT_ID"], name=attrs["NAME"], reported_status=attrs["STATUS"],
                major_commodity=attrs["COM_MAJOR"], mining_method=attrs.get("MIN_METHOD") or None,
                geological_region=attrs.get("GEOLREGION") or None, map_sheet=attrs.get("MAP100") or None,
                mineral_field=attrs.get("MIN_FIELD") or None, occurrence_size=attrs.get("OCCUR_SIZE") or None,
                deposit_model=attrs.get("MODEL") or None,
                longitude=lon, latitude=lat)


def parse(raw, today):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if (len(set(archive.namelist())) != len(archive.namelist())
                or sum(f.file_size for f in archive.infolist()) > 6_000_000):
            raise ValueError("Oversize or duplicate archive members")
        stamp = date(*archive.getinfo("MINESITES.kml").date_time[:3])
        if stamp > today:
            raise ValueError("Map export dated in future")
        schema = ET.fromstring(archive.read("MINESITES_kml.kml"))
        root = ET.fromstring(archive.read("MINESITES.kml"))
    if not FIELDS <= {f.get("name") for f in schema.findall(".//{*}SimpleField")}:
        raise ValueError("Changed mine fields")
    doc, = root.findall("{*}Document")
    marks = doc.findall("{*}Placemark")
    if (doc.findtext("{*}name") != "MINESITES" or not marks
            or len(root.findall(".//{*}Placemark")) != len(marks)
            or any(m.get("id") != f"kml_{i}" for i, m in enumerate(marks, 1))):
        raise ValueError("Unexpected or incomplete mines layer")
    # A bad coordinate does not make a duplicated MODAT ID unambiguous.
    ids = Counter((cell.text or "").strip() for mark in marks for cell in
                  mark.findall("{*}ExtendedData/{*}SchemaData/{*}SimpleData[@name='MODAT_ID']"))
    rows, skipped = [], []
    for pos, mark in enumerate(marks, 1):
        try:
            row = point(mark)
            key = row["modat_id"]
            if ids[key] > 1:
                raise ValueError("Duplicate MODAT ID " + key)
            rows.append(row)
        except (ValueError, KeyError) as exc:
            skipped.append(dict(position=pos, name=mark.findtext("{*}name"), reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable mine points")
    return rows, skipped, stamp


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="site name fragment")
    parser.add_argument("--commodity", help="exact major commodity, e.g. Gold")
    parser.add_argument("--status", help="exact reported label, e.g. Operating mine")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.page <= 0 or any(v is not None and not plain(v) for v in (args.name, args.commodity, args.status)):
            raise Invalid("Choose a positive page number and nonblank filters")
        fragment = plain(args.name)
        brackets = "(" in fragment or ")" in fragment
        name = site_name(args.name, keep_brackets=brackets)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
        expected, actual = urlsplit(URL), urlsplit(final)
        if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
                or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
            raise ValueError("Redirect changed the requested source")
        today = datetime.now(ACST).date()
        points, skipped, stamp = parse(raw, today)
        meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=stamp.isoformat())
        meta.update(layer_count=len(points) + len(skipped), partial=bool(skipped), skipped_count=len(skipped),
                    skipped=skipped, notice=NOTICE, export_date=stamp.isoformat())
        if (today - stamp).days > 90:
            meta["notice"] += " Map export over 90 days old."
        exact = {"major_commodity": commodity(args.commodity), "reported_status": args.status}
        for key, value in exact.items():
            options = sorted({r[key] for r in points})
            if value and plain(value) not in {plain(v) for v in options}:
                if skipped:
                    raise ValueError("Skipped points could match")
                raise Invalid("Choose " + key + " from readable values: " + ", ".join(options))
        w, s, e, n = args.bbox or (-180, -90, 180, 90)
        found = [r for r in points if name in site_name(r["name"], keep_brackets=brackets)
                 and all(not v or plain(v) == plain(r[k]) for k, v in exact.items())
                 and w <= r["longitude"] <= e and s <= r["latitude"] <= n]
        start = (args.page - 1) * PAGE
        rows = found[start:start + PAGE]
        if not found and skipped:
            raise ValueError("Skipped points could match")
        if not rows:
            raise Invalid("No matching points on this page among readable records. Check filters and page.")
        more = start + len(rows) < len(found)
        meta.update(total=len(found), returned=len(rows), page=args.page, next_page=args.page + 1 if more else None,
                    paging_complete=not more)
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", id=r["modat_id"], properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in rows], meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}", meta,
                              retry_after=exc.retry_after)
    except (ValueError, LookupError, ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify mines layer: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        if m.get("partial"):
            print("Partial, skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "CC BY 4.0 | export", m["latest_data"], "| retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "matches | layer", m["layer_count"],
              "| page", m["page"], "next", m["next_page"] or "none")
        print(m["notice"])
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["modat_id"], r["name"], r["reported_status"], r["major_commodity"],
                  r["mining_method"] or "method unknown", r["geological_region"] or "region unknown",
                  r["map_sheet"] or "map sheet unknown", f'WGS84 {r["longitude"]}, {r["latitude"]}', sep=" | ")
            print("  Mineral field", r["mineral_field"] or "unknown", "| occurrence size",
                  r["occurrence_size"] or "unknown", "| deposit model", r["deposit_model"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
