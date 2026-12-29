#!/usr/bin/env python3
"""Read the Transport for NSW Bike Parking Summary worksheet."""
import argparse
import html
import unicodedata
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "opendata.transport.nsw.gov.au"
CATALOGUE = f"https://{HOST}/data/api/3/action/package_show?id=bike-parking"
RID = "63464371-c072-4781-a176-33fd895f2e61"
OWNER = "Transport for NSW"
NOTE = ("Summary worksheet only. Listed capacities do not establish opening, availability or individual access. "
        "Blank or TBA details are unknown. Map points are approximate.")
HEADER = ["TSN", "Suburb", "Interchange Type", "SITE_ID", "Location", "Type", "Total Lockers at Location",
          "Total Spaces at Shed", "Bike Rack Spaces", "Vertical Hanging Spaces", "Multi-tier Bike Parking Spaces",
          "Latitude", "Longitude"]
COLUMNS = "ABCDEFGHIJKLM"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def table(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        def xml(path):
            if z.namelist().count(path) != 1 or z.getinfo(path).file_size > 4_000_000:
                raise ValueError("unexpected workbook part")
            return ET.fromstring(z.read(path))

        sheet, = [s for s in xml("xl/workbook.xml").findall(".//{*}sheet") if s.get("name") == "Bike Parking Summary"]
        link, = [r for r in xml("xl/_rels/workbook.xml.rels") if r.get("Id") == sheet.attrib[REL]]
        if not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", link.attrib["Target"]):
            raise ValueError("changed summary worksheet reference")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")) for s in xml("xl/sharedStrings.xml")]
        doc = xml("xl/" + link.attrib["Target"])
    rows = doc.findall("{*}sheetData/{*}row")
    if len(rows) < 2 or doc.find("{*}dimension").get("ref") != f"A1:M{len(rows)}":
        raise ValueError("incomplete summary")
    result, skipped = [], []
    for i, row in enumerate(rows, 1):
        values = {}
        try:
            read_cells(row, i, strings, values)
            if i == 1:
                if [values.get(k) for k in COLUMNS] != HEADER:
                    raise ValueError("changed summary columns")
            else:
                result.append(record(values))
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            if i == 1:
                raise
            label = values.get("E") or values.get("B") or "unknown location"
            skipped.append(f"row {i} ({label}): {exc}")
    return result, skipped


def read_cells(row, i, strings, values):
    for cell in row.findall("{*}c"):
        ref = cell.attrib["r"]
        if not re.fullmatch(f"[A-M]{i}", ref) or ref[0] in values:
            raise ValueError("unexpected cell reference")
        val = cell.findtext("{*}v")
        if cell.get("t") == "s":
            if not val or not val.isdigit():
                raise ValueError("invalid shared string")
            val = strings[int(val)]
        elif cell.get("t", "n") != "n" or (cell.find("{*}f") is not None and not val):
            raise ValueError("unexpected cell type or missing cached result")
        values[ref[0]] = (val or "").strip() or None


def record(values):
    def field(key):
        value = values.get(key)
        return None if value == "TBA" else value

    def count(key):
        value = field(key)
        if value is None:
            return None
        if not value.isdigit():
            raise ValueError("invalid capacity")
        return int(value)

    kind = field("F")
    if not field("B") or not field("C") or kind not in ("Bike Locker", "Bike Shed"):
        raise ValueError("missing suburb, interchange or type")
    lockers, spaces, rack, hanging, tier = map(count, "GHIJK")
    parts = [v for v in (rack, hanging, tier) if v is not None]
    if (kind == "Bike Locker" and (spaces is not None or parts)) or (kind == "Bike Shed" and lockers is not None):
        raise ValueError("conflicting parking types")
    if parts and sum(parts) != spaces:
        raise ValueError("shed capacity disagrees with space breakdown")
    point = None
    if field("L") or field("M"):
        lat, lon = float(field("L")), float(field("M"))
        if not (-38 < lat < -27 and 140 < lon < 154):
            raise ValueError("unexpected NSW coordinates")
        point = [lon, lat]
    return dict(tsn=field("A"), site_id=field("D"),
                suburb=field("B"), interchange=field("C"), location=field("E"), parking_type=kind,
                lockers=lockers, shed_spaces=spaces, rack_spaces=rack, vertical_hanging_spaces=hanging,
                multi_tier_spaces=tier, point=point)


def matches(row, args):
    if args.search:
        term = plain(args.search)
        if (term not in (row["tsn"], row["site_id"], plain(row["interchange"]))
                and not any(term in plain(row[k]) for k in ("suburb", "location"))):
            return False
    if args.interchange and plain(args.interchange) != plain(row["interchange"]):
        return False
    if args.type and row["parking_type"] != "Bike " + args.type.title():
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return row["point"] is not None and w <= row["point"][0] <= e and s <= row["point"][1] <= n
    return True


def catalogue():
    url = CATALOGUE
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000,
                                         accept="application/json,*/*", expect_json=True)
    # CKAN may canonicalise the endpoint with a trailing slash before the query.
    if final not in (url, url.replace("?", "/?", 1)):
        raise ValueError("Redirect changed the CKAN request")
    return json.loads(body)


def lookup(args):
    if not 1 <= args.limit <= 500 or (args.search is not None and not plain(args.search)):
        raise Invalid("use a nonblank search and a limit of 1–500")
    if args.interchange is not None and not plain(args.interchange):
        raise Invalid("supply an interchange type")
    options = dict(allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    info = catalogue()
    if info["success"] is not True or info["result"]["name"] != "bike-parking":
        raise ValueError("unexpected catalogue result")
    item, = [r for r in info["result"]["resources"] if r["id"] == RID]
    url = item["url"]
    prefix = f"https://{HOST}/data/dataset/{info['result']['id']}/resource/{RID}/download/"
    if (item["name"] != "Bike Sheds and Lockers" or item["format"] != "XLSX"
            or not re.fullmatch(re.escape(prefix) + r"[^/?#]+\.xlsx", url)):
        raise ValueError("changed workbook resource")
    stamp, = re.findall(r"Updated ([A-Za-z]+ [0-9]{4})", item["description"])
    period = datetime.strptime(stamp, "%B %Y").date()
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    modified = datetime.fromisoformat(item["last_modified"]).date()
    if not period <= modified <= today:
        raise ValueError(f"invalid workbook period {stamp}")
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final != url:
        raise ValueError("redirect changed the bike parking workbook")
    if len(body) != item["size"]:
        raise ValueError("workbook length differs from catalogue")
    rows, skipped = table(body)
    found = [r for r in rows if matches(r, args)]
    if skipped:
        warning = f"Skipped {len(skipped)} facilities: " + " | ".join(skipped)
        if not found:
            raise ValueError("Incomplete summary. " + warning)
    if not found:
        raise Invalid("no matching published facilities, coverage unknown")
    results = found[:args.limit]
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=period.strftime("%Y-%m"))
    meta.update(file_modified=modified.isoformat(), listed=len(rows), missing_points=sum(not r["point"] for r in rows),
                matched=len(found), returned=len(results), paging_complete=True, truncated=len(found) > len(results),
                warning=NOTE)
    if skipped:
        meta.update(partial=True, skipped=len(skipped), warning=NOTE + " " + warning)
    if (today - period).days > 186:
        meta["warning"] += " Workbook period over 186 days old. Capacities may be stale."
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=r["point"]) if r["point"] else None)
                                 for r in results], meta)
    return result_envelope(results, meta)


def display(data):
    meta = data["meta"]
    print(f"{OWNER} | {meta['returned']} of {meta['matched']} matches | data {meta['latest_data']}")
    print(meta["source_url"], "| retrieved", meta["retrieved_at"], "| CC BY 4.0")
    print(meta["warning"])
    for row in data["results"]:
        print(row["parking_type"], row["suburb"], row["interchange"], row["location"] or "unknown location", sep=" | ")
        print("TSN", row["tsn"] or "unknown", "| Site ID", row["site_id"] or "unknown")
        keys = ["lockers"] if row["parking_type"] == "Bike Locker" else [
            "shed_spaces", "rack_spaces", "vertical_hanging_spaces", "multi_tier_spaces"]
        print(" | ".join(f"{key} {row[key] if row[key] is not None else 'unknown'}" for key in keys))
        print("Longitude, latitude", row["point"] or "unknown")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="part of suburb or location, or exact interchange, TSN or site ID")
    parser.add_argument("--interchange", help="exact interchange type, e.g. Ferry, Metro or Train")
    parser.add_argument("--type", choices=["locker", "shed"])
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = any(v in ("--json", "--format") or v.startswith("--format=") for v in argv)
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
        if machine:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, ET.ParseError, AttributeError, IndexError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        code, message = 6, f"cannot verify bike parking: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(CATALOGUE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
