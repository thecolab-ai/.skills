#!/usr/bin/env python3
"""Find Dunedin public toilet map points by location and council amenity flags."""
import argparse
import json
from pathlib import Path
import sys
import unicodedata
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

LAYER = "https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Recreation/FeatureServer/1"
OWNER = "Dunedin City Council"
FLAGS = {"left": "ACCESSIBLE_L", "right": "ACCESSIBLE_R", "baby": "BABY", "parking": "PARKING",
         "unisex": "UNISEX", "sanitary-bin": "SANITARY_BIN"}
TEXT = {"location": "LOCATION", "description": "LOCATION_DESCRIPTION", "hours": "HOURS",
        "facility": "FACILITY", "toilets": "TOILETS"}
FIELDS = ",".join(["OBJECTID", *TEXT.values(), *FLAGS.values()])
NOTE = ("Source date unknown. Hours are published NZ local text. Current access unknown. "
        "Blank flags mean unknown. Left/right are accessible toilet exchange flags. Parking means nearby.")
LIMIT = 1000


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def query(**params):
    url = LAYER + "/query?" + urlencode(dict(where="1=1", **params))
    data = nzfetch.fetch_json(url, allowed_hosts={"apps.dunedin.govt.nz"}, timeout=15, max_bytes=1_000_000)
    if not isinstance(data, dict):
        raise ValueError("Invalid ArcGIS response")
    if "error" in data:
        code = data["error"].get("code")
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        raise ValueError(f"ArcGIS query failed ({code})")
    return data


def read_feature(feature):
    props = feature["properties"]
    oid = props["OBJECTID"]
    if feature["type"] != "Feature" or type(oid) is not int or oid < 1 or feature["id"] != oid:
        raise ValueError("Invalid toilet feature identifier")
    geometry = feature["geometry"]
    lon, lat = geometry["coordinates"]
    if (geometry["type"] != "Point" or not all(type(v) in (float, int) for v in (lon, lat))
            or not (169 < lon < 172 and -47 < lat < -44)):
        raise ValueError("Expected a WGS84 point near Dunedin")
    row = {"object_id": oid}
    for key, source in TEXT.items():
        value = props[source]
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"Unexpected {source} field")
        row[key] = (value or "").strip() or None
    if not row["location"] or not row["description"]:
        raise ValueError("Missing toilet location")
    flags = {name: props[field] for name, field in FLAGS.items()}
    if not all(v in ("Yes", "No", None) for v in flags.values()):
        raise ValueError("Unrecognised council amenity flag")
    row["flags"] = flags
    return dict(type="Feature", properties=row, geometry=geometry)


def all_sites():
    count = query(f="json", returnCountOnly="true")["count"]
    if type(count) is not int or not 1 <= count <= LIMIT:
        raise ValueError("Empty or unexpectedly large toilet layer")
    page = query(f="geojson", outSR=4326, outFields=FIELDS, resultRecordCount=LIMIT)
    if (page["type"] != "FeatureCollection" or page.get("exceededTransferLimit") or page.get("next")
            or page.get("crs") or not isinstance(page["features"], list) or len(page["features"]) != count):
        raise ValueError("Incomplete or changed toilet layer")
    sites = [read_feature(f) for f in page["features"]]
    if len({s["properties"]["object_id"] for s in sites}) != count:
        raise ValueError("Duplicate toilet identifiers")
    return sites


def fold(value):
    return unicodedata.normalize("NFD", value.casefold()).replace("\u0304", "")


def matches(site, name, args):
    row = site["properties"]
    if not any(name in fold(row[key]) for key in ("location", "description")):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        lon, lat = site["geometry"]["coordinates"]
        if not (west <= lon <= east and south <= lat <= north):
            return False
    return all(row["flags"][flag] == "Yes" for flag in args.require)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="part of street or location description")
    parser.add_argument("--require", choices=FLAGS, action="append", default=[], help="require a Yes flag, repeatable")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        term = fold(args.location.strip()) if args.location is not None else ""
        if args.location is not None and not term:
            raise InputError("Enter a nonblank location")
        sites = all_sites()
        found = [s for s in sites if matches(s, term, args)]
        if not found:
            raise InputError("No matching council records. Missing amenity flags do not rule out facilities.")
        meta = provenance(LAYER, OWNER, licence="Acknowledge Dunedin City Council. No layer-specific licence stated.")
        meta.update(total=len(found), layer_total=len(sites), paging_complete=True, note=NOTE,
                    timezone="Pacific/Auckland", coordinates="WGS84 longitude, latitude (degrees)")
        if args.format == "geojson":
            return geojson_envelope(found, meta)
        return result_envelope([dict(f["properties"], geometry=f["geometry"]) for f in found], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(LAYER, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(LAYER, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Unexpected toilet map data: {exc}", provenance(LAYER, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv or any(a.split("=")[0] == "--format" for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['total']} of {meta['layer_total']} points | {meta['coordinates']}")
        print(f"{LAYER} retrieved {meta['retrieved_at']}\n{NOTE}")
        for row in data["results"]:
            print(f"\n{row['location']} · {row['description']} · {row['geometry']['coordinates']}")
            print(f"Hours · {row['hours'] or 'unknown'}")
            print("  ".join(f"{key}={value or 'unknown'}" for key, value in row["flags"].items()))
            for field in ("facility", "toilets"):
                if row[field]:
                    print(row[field])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
