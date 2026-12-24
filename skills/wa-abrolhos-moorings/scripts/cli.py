#!/usr/bin/env python3
"""Compare WA public mooring records in the Houtman Abrolhos Islands."""
import argparse
import html
import re
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Department of Primary Industries and Regional Development, Western Australia"
NOTICE = "State of Western Australia, DPIRD. Map DPIRD-085, CC BY 4.0, filtered and reprojected. Web table separately copyrighted."
PAGE = "https://www.dpird.wa.gov.au/individuals/recreational-fishing/marine-protected-areas/houtman-abrolhos-islands/houtman-abrolhos-islands-mooring-locations/"
LAYER = "https://public-services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/Transport/MapServer/8"
CATALOGUE = "https://catalogue.data.wa.gov.au/api/3/action/package_show?id=abrolhos-islands-public-moorings"
AWST = timezone(timedelta(hours=8), "AWST")
FIELDS = "mooring_number,location,island_group,depth_metres,vessel_size_metres"
SCOPE = ("Historical directory records only. Current depths, conditions and availability unknown. "
         "Values can conflict. Do not use for navigation, anchoring or vessel suitability.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--number", help="mooring number such as AI-09 or 9")
    parser.add_argument("--location", help="part of a location from either listing")
    parser.add_argument("--group", help="part of an island group name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if args.number is not None:
        match = re.fullmatch(r"(?:ai\s*-?\s*)?0*([1-9][0-9]{0,3})", args.number.strip(), re.I)
        if not match:
            raise InvalidInput("Invalid AI mooring number")
        args.number = int(match[1])
    if any(v is not None and not v.strip() for v in (args.location, args.group)):
        raise InvalidInput("Use nonblank filters")
    return args


def query(**options):
    url = LAYER + "/query?" + urlencode({"where": "1=1", "f": "json", **options})
    data = nzfetch.fetch_json(url, allowed_hosts={"public-services.slip.wa.gov.au"}, timeout=15, max_bytes=3_000_000)
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("ArcGIS mooring layer unavailable")
    return data


def catalogue_date():
    data = nzfetch.fetch_json(CATALOGUE, allowed_hosts={"catalogue.data.wa.gov.au"}, timeout=10, max_bytes=500_000)
    package = data["result"]
    if (data["success"] is not True or package["name"] != "abrolhos-islands-public-moorings"
            or package["state"] != "active" or package["license_id"] != "cc-by"
            or LAYER not in [r["url"] for r in package["resources"]]):
        raise ValueError("WA catalogue no longer identifies this public layer")
    updated = date.fromisoformat(package["last_updated_on"])
    if updated > datetime.now(AWST).date():
        raise ValueError("WA catalogue date is in the future")
    return updated


def number(label):
    match = re.fullmatch(r"AI\s*-\s*(\d{1,4})", label)
    if not match or int(match[1]) < 1:
        raise ValueError("Invalid mooring number")
    return int(match[1])


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).replace("\u200b", "").split())


def web_tables():
    page = nzfetch.fetch_text(PAGE, allowed_hosts={"www.dpird.wa.gov.au"}, timeout=15, max_bytes=1_500_000)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    stamp = re.search(r'<meta [^>]*article:modified_time[^>]*content="([^"]+)"', page)
    intro = re.search(r"The (\d+) public moorings managed by DPIRD", clean(page))
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S | re.I)
    if not stamp or not intro or len(tables) != 4 or "\ufffd" in page:
        raise ValueError("Changed DPIRD location page")
    modified = datetime.fromisoformat(stamp[1].replace("Z", "+00:00"))
    if modified.tzinfo is None or modified > datetime.now(AWST):
        raise ValueError("Invalid page timestamp")
    records = {}
    for table in tables:
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S | re.I)
        if len(rows) < 2 or clean(rows[0]) != "Location Mooring number Latitude Longitude Depth (metres)":
            raise ValueError("Unexpected mooring table headers")
        for row in rows[1:]:
            location, code, _, _, depth = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S | re.I)]
            key = number(code)
            if (not location or key in records or not re.fullmatch(r"\d+(?:\.\d+)?\s*m", depth)
                    or not 0 < float(depth[:-1]) < 500):
                raise ValueError("Bad or repeated mooring row")
            records[key] = (location, float(depth[:-1]))
    return records, modified, int(intro[1])


def directory(tables):
    data = query(outFields=FIELDS, outSR=4326)
    if (data["geometryType"] != "esriGeometryPoint" or data["spatialReference"]["wkid"] != 4326
            or not isinstance(data["features"], list) or data.get("exceededTransferLimit", False) is not False):
        raise ValueError("Expected complete WGS84 map points")
    records = {}
    for feature in data["features"]:
        attrs = feature["attributes"]
        key = number(attrs["mooring_number"])
        if key in records or key not in tables:
            raise ValueError("Map and table numbers do not agree")
        name, depth = tables[key]
        for field in ("location", "island_group"):
            if not isinstance(attrs[field], str) or not attrs[field].strip() or "\ufffd" in attrs[field]:
                raise ValueError("Invalid map location or group")
        for field in ("depth_metres", "vessel_size_metres"):
            if type(attrs[field]) not in (int, float) or not 0 < attrs[field] < 500:
                raise ValueError("Invalid map measurements")
        lon, lat = feature["geometry"]["x"], feature["geometry"]["y"]
        if (type(lon) not in (int, float) or type(lat) not in (int, float)
                or not (113 < lon < 115 and -30 < lat < -27)):
            raise ValueError("Invalid Abrolhos map coordinates")
        records[key] = {"number": key, "map_code": attrs["mooring_number"], "island_group": attrs["island_group"],
                        "map_location": attrs["location"], "table_location": name,
                        "names_differ": name != attrs["location"], "map_depth_m": attrs["depth_metres"],
                        "table_depth_m": depth, "depths_differ": depth != attrs["depth_metres"],
                        "map_vessel_size_m": attrs["vessel_size_metres"], "longitude": lon, "latitude": lat}
    if records.keys() != tables.keys():
        raise ValueError("Incomplete map or web tables")
    return [records[k] for k in sorted(records)]


def matches(row, args):
    if args.number and args.number != row["number"]:
        return False
    if args.location and not any(args.location.strip().casefold() in row[k].casefold()
                                 for k in ("map_location", "table_location")):
        return False
    if args.group and args.group.strip().casefold() not in row["island_group"].casefold():
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["longitude"] <= east and south <= row["latitude"] <= north
    return True


def run(argv):
    meta = provenance(LAYER, OWNER, licence=NOTICE)
    try:
        args = arguments(argv)
        updated = catalogue_date()
        tables, modified, intro = web_tables()
        all_rows = directory(tables)
        rows = [r for r in all_rows if matches(r, args)]
        note = SCOPE
        if intro != len(all_rows):
            note += f" Page text says {intro} moorings but its tables and map each list {len(all_rows)}."
        if (datetime.now(AWST).date() - min(updated, modified.astimezone(AWST).date())).days > 365:
            note += " At least one source date is over a year old."
        meta = provenance(LAYER, OWNER, licence=NOTICE, latest_data=updated.isoformat())
        meta.update(catalogue_url=CATALOGUE, table_url=PAGE, page_modified=modified.isoformat(),
                    page_intro_total=intro, directory_total=len(all_rows), returned=len(rows),
                    paging_finished=True, note=note)
        if not rows:
            raise InvalidInput("No matching moorings")
        if args.format == "geojson":
            return geojson_envelope([{"type": "Feature", "id": r["number"], "properties": r,
                                      "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                     for r in rows], meta)
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, KeyError, TypeError, nzfetch.UnexpectedReply) as exc:
        return error_envelope(6, f"Invalid mooring data: {exc}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = run(argv)
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f'{LAYER} | catalogue {meta["latest_data"]} | retrieved {meta["retrieved_at"]}')
        print(f'{PAGE} | modified {meta["page_modified"]}')
        print(f'{meta["returned"]} matches of {meta["directory_total"]} records. All matches shown.')
        print(meta["note"])
        for r in data["results"]:
            print(r["map_code"], r["island_group"], "DEPTH CONFLICT" if r["depths_differ"] else "")
            print(f'  Map: {r["map_location"]} | depth {r["map_depth_m"]} m | vessel size field {r["map_vessel_size_m"]} m')
            print(f'  Table: {r["table_location"]} | depth {r["table_depth_m"]} m')
            print(f'  Map lat {r["latitude"]}, lon {r["longitude"]}')
        print(NOTICE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
