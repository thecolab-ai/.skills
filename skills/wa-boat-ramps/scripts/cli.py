#!/usr/bin/env python3
"""Find public boat ramps and paddle craft launches in Western Australia."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Department of Transport, Western Australia"
NOTICE = "Department of Transport (2022), Public Boat Ramps (DOT-033), CC BY 4.0. Filtered and reprojected."
LAYER = "https://public-services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/Infrastructure_and_Utilities/MapServer/48"
CATALOGUE = "https://catalogue.data.wa.gov.au/api/3/action/package_show?id=boat-ramps"
AWST = timezone(timedelta(hours=8), "AWST")
KINDS = {"sealed": (49, "Sealed Ramp"), "unsealed": (50, "Unsealed Ramp"), "paddle": (51, "Paddlecraft Launching")}
PLACES = ("name_of_boat_ramp", "assetdesc")
COUNTS = ("boat_ramps", "trailer_car_parks", "carparks", "finger_jetties")
LABELS = (*PLACES, "boat_ramp_type1", "boat_ramp_type2", "car_park_capacity")
FIELDS = ("objectid", *LABELS, *COUNTS)
SCOPE = ("Directory only. Access and availability unknown. Parking labels may disagree with counts. "
         "Null counts are unreported.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(required=True)
    find = sub.add_parser("find", help="Find launch points", allow_abbrev=False)
    find.add_argument("text", nargs="?", help="part of a launch name or description")
    find.add_argument("--kind", choices=KINDS, help="Primary launch type")
    find.add_argument("--page", type=int, default=1, help="1-based page of 25 places")
    find.add_argument("--json", action="store_true")
    add_spatial_arguments(find)
    args = parser.parse_args(argv)
    if args.page < 1 or (args.text is not None and not args.text.strip()):
        raise InvalidInput("Use a positive page number and nonblank search text")
    return args


def query(layer, **options):
    url = layer + "/query?" + urlencode({"where": "1=1", "f": "json", **options})
    data = nzfetch.fetch_json(url, allowed_hosts={"public-services.slip.wa.gov.au"}, timeout=15, max_bytes=4_000_000)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("ArcGIS error or incomplete launch point layer")
    return data


def catalogue_date():
    data = nzfetch.fetch_json(CATALOGUE, allowed_hosts={"catalogue.data.wa.gov.au"}, timeout=10, max_bytes=500_000)
    package = data["result"]
    if (data["success"] is not True or package["name"] != "boat-ramps"
            or package["state"] != "active" or package["license_id"] != "cc-by"
            or LAYER not in [r["url"] for r in package["resources"]]):
        raise ValueError("WA catalogue no longer identifies this public layer")
    updated = date.fromisoformat(package["last_updated_on"])
    if updated > datetime.now(AWST).date():
        raise ValueError("WA catalogue date is in the future")
    return updated


def record(feature):
    attrs = feature["attributes"]
    if not isinstance(attrs, dict):
        raise ValueError("Missing launch point attributes")
    if type(attrs["objectid"]) is not int:
        raise ValueError("Invalid launch point identifier")
    for key in LABELS:
        value = attrs[key]
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"Invalid {key}")
    if not (attrs["assetdesc"] or "").strip():
        raise ValueError("Missing launch description")
    for key in COUNTS:
        count = attrs[key]
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError(f"Invalid {key}")
    lon, lat = feature["geometry"]["x"], feature["geometry"]["y"]
    if (type(lon) not in (int, float) or type(lat) not in (int, float)
            or not (111 <= lon <= 130 and -36 <= lat <= -12)):
        raise ValueError("Invalid WA launch point")
    return {**{k: attrs[k] for k in FIELDS}, "longitude": lon, "latitude": lat}


def points(kind):
    number, title = KINDS[kind]
    layer = LAYER.rsplit("/", 1)[0] + "/" + str(number)
    data = query(layer, outFields=",".join(FIELDS), outSR=4326)
    count = query(layer, returnCountOnly="true")["count"]
    if data["geometryType"] != "esriGeometryPoint" or data["spatialReference"]["wkid"] != 4326:
        raise ValueError("Expected WGS84 launch points")
    features = data["features"]
    if type(count) is not int or not isinstance(features, list) or not features or len(features) != count:
        raise ValueError("Empty or incomplete launch point layer")
    rows = [record(f) for f in features]
    if any(r["boat_ramp_type1"] != title for r in rows):
        raise ValueError("Unexpected primary launch type in layer")
    return rows


def select(rows, args):
    if len({r["objectid"] for r in rows}) != len(rows):
        raise ValueError("Duplicate launch point identifier")
    if args.kind:
        rows = [r for r in rows if r["boat_ramp_type1"] == KINDS[args.kind][1]]
    if args.text:
        text = args.text.strip().casefold()
        rows = [r for r in rows if any(text in (r[k] or "").casefold() for k in PLACES)]
    if args.bbox:
        left, bottom, right, top = args.bbox
        rows = [r for r in rows if left <= r["longitude"] <= right and bottom <= r["latitude"] <= top]
    return sorted(rows, key=lambda r: r["objectid"])


def run(argv):
    meta = provenance(LAYER, OWNER, licence=NOTICE)
    try:
        args = arguments(argv)
        updated = catalogue_date()
        directory = [r for kind in KINDS for r in points(kind)]
        rows = select(directory, args)
        meta = provenance(LAYER, OWNER, licence=NOTICE, latest_data=updated.isoformat())
        note = SCOPE
        if (datetime.now(AWST).date() - updated).days > 90:
            note = "Catalogue date over 90 days old. " + note
        start = (args.page - 1) * 25
        page = rows[start:start + 25]
        more = start + len(page) < len(rows)
        meta.update(catalogue_url=CATALOGUE, directory_total=len(directory), matches=len(rows), page=args.page,
                    returned=len(page), next_page=args.page + 1 if more else None, paging_finished=not more,
                    note=note)
        if not page:
            raise InvalidInput("No matching launch records on this page")
        if args.format == "geojson":
            return geojson_envelope([{"type": "Feature", "id": r["objectid"], "properties": r,
                                      "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                     for r in page], meta)
        return result_envelope(page, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, KeyError, TypeError, nzfetch.UnexpectedReply) as exc:
        return error_envelope(6, f"Invalid launch point data: {exc}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = run(argv)
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f'{LAYER} | catalogue {meta["latest_data"]} | retrieved {meta["retrieved_at"]}')
        print(f'{meta["returned"]} of {meta["matches"]} matches. Next page {meta["next_page"] or "none"}.')
        print(meta["note"])
        for row in data["results"]:
            print(f'{row["name_of_boat_ramp"] or "Unnamed"} | {row["assetdesc"]} | '
                  f'{row["boat_ramp_type1"]} | secondary {row["boat_ramp_type2"] or "unknown"} | '
                  f'lon {row["longitude"]}, lat {row["latitude"]}')
            print("  " + ", ".join(f"{k.replace('_', ' ')}: {row[k] if row[k] is not None else 'unknown'}"
                                   for k in (*COUNTS, "car_park_capacity")))
        print(NOTICE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
