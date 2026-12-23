#!/usr/bin/env python3
"""Find stopping places listed by Main Roads Western Australia."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Main Roads Western Australia"
NOTICE = ("The Commissioner of Main Roads is the creator and owner of the data and Licenced Material, "
          "which is accessed pursuant to a Creative Commons (Attribution) Licence, which has a disclaimer "
          "of warranties and limitation of liability.")
LAYER = "https://gisservices.mainroads.wa.gov.au/arcgis/rest/services/OpenData/RoadAssets_DataPortal/MapServer/19"
CATALOGUE = "https://catalogue.data.wa.gov.au/api/3/action/package_show?id=mrwa-road-stopping-places"
AWST = timezone(timedelta(hours=8), "AWST")
PLACES = ("ROAD", "ROAD_NAME", "COMMON_USAGE_NAME", "RA_NAME", "LG_NAME", "REST_AREA_NAME")
FLAGS = ("STAY_24_HOUR", "CONSTRUCTED_SHELTER", "NATURAL_SHADE", "ACCESSIBLE_TOILETS",
         "EFFLUENT_DUMP_SITE", "ACCESSIBLE_TABLES")
COUNTS = ("NUMBER_OF_BINS", "NUMBER_OF_TOILETS", "NUMBER_OF_TABLES")
FIELDS = ("OBJECTID", *PLACES, "REST_AREA_TYPE", "SURFACE", *FLAGS, *COUNTS)
FACILITIES = {"toilets": "NUMBER_OF_TOILETS", "accessible-toilets": "ACCESSIBLE_TOILETS",
              "dump-site": "EFFLUENT_DUMP_SITE", "shade": "NATURAL_SHADE",
              "shelter": "CONSTRUCTED_SHELTER", "stay-24h": "STAY_24_HOUR"}
SCOPE = "Directory only. No live confirmation of access, facilities or permission to camp."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(required=True)
    find = sub.add_parser("find", help="Find stopping places", allow_abbrev=False)
    find.add_argument("text", nargs="?", help="road, region, local government or site name")
    find.add_argument("--facility", choices=FACILITIES)
    find.add_argument("--page", type=int, default=1, help="1-based page of 25 places")
    find.add_argument("--json", action="store_true")
    add_spatial_arguments(find)
    args = parser.parse_args(argv)
    if args.page < 1 or (args.text is not None and not args.text.strip()):
        raise InvalidInput("Use a positive page number and nonblank search text")
    return args


def query(**options):
    url = LAYER + "/query?" + urlencode({"where": "1=1", "f": "json", **options})
    data = nzfetch.fetch_json(url, allowed_hosts={"gisservices.mainroads.wa.gov.au"}, timeout=15, max_bytes=4_000_000)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("ArcGIS error or incomplete stopping place layer")
    return data


def catalogue_date():
    data = nzfetch.fetch_json(CATALOGUE, allowed_hosts={"catalogue.data.wa.gov.au"}, timeout=10, max_bytes=500_000)
    package = data["result"]
    if (data["success"] is not True or package["name"] != "mrwa-road-stopping-places"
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
        raise ValueError("Missing stopping place attributes")
    if type(attrs["OBJECTID"]) is not int:
        raise ValueError("Invalid stopping place identifier")
    for key in (*PLACES, "REST_AREA_TYPE", "SURFACE"):
        value = attrs[key]
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"Invalid {key}")
    if not attrs["ROAD_NAME"] or not attrs["REST_AREA_TYPE"]:
        raise ValueError("Missing road name or place type")
    for key in FLAGS:
        if attrs[key] not in ("Yes", "No", "Unknown", None):
            raise ValueError(f"Unexpected {key} value")
    for key in COUNTS:
        count = attrs[key]
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError(f"Invalid {key}")
    lon, lat = feature["geometry"]["x"], feature["geometry"]["y"]
    if (type(lon) not in (int, float) or type(lat) not in (int, float)
            or not (111 <= lon <= 130 and -36 <= lat <= -12)):
        raise ValueError("Invalid WA stopping place point")
    return {**{k: attrs[k] for k in FIELDS}, "longitude": lon, "latitude": lat}


def select(data, count, args):
    if data["geometryType"] != "esriGeometryPoint" or data["spatialReference"]["wkid"] != 4326:
        raise ValueError("Expected WGS84 stopping place points")
    features = data["features"]
    if type(count) is not int or not isinstance(features, list) or not features or len(features) != count:
        raise ValueError("Empty or incomplete stopping place layer")
    rows = [record(f) for f in features]
    if len({r["OBJECTID"] for r in rows}) != count:
        raise ValueError("Duplicate stopping place identifier")
    if args.text:
        text = args.text.strip().casefold()
        rows = [r for r in rows if any(text in (r[k] or "").casefold() for k in PLACES)]
    if args.bbox:
        left, bottom, right, top = args.bbox
        rows = [r for r in rows if left <= r["longitude"] <= right and bottom <= r["latitude"] <= top]
    unknown = 0
    if args.facility:
        field = FACILITIES[args.facility]
        unknown = sum(r[field] in (None, "Unknown") for r in rows)
        if field in COUNTS:
            rows = [r for r in rows if r[field] is not None and r[field] > 0]
        else:
            rows = [r for r in rows if r[field] == "Yes"]
    return sorted(rows, key=lambda r: r["OBJECTID"]), unknown


def run(argv):
    meta = provenance(LAYER, OWNER, licence=NOTICE)
    try:
        args = arguments(argv)
        data = query(outFields=",".join(FIELDS), outSR=4326)
        count = query(returnCountOnly="true")["count"]
        rows, unknown = select(data, count, args)
        updated = catalogue_date()
        meta = provenance(LAYER, OWNER, licence=NOTICE, latest_data=updated.isoformat())
        note = SCOPE
        if (datetime.now(AWST).date() - updated).days > 30:
            note = "Catalogue date over 30 days old. Present facilities unknown. " + note
        start = (args.page - 1) * 25
        page = rows[start:start + 25]
        more = start + len(page) < len(rows)
        meta.update(catalogue_url=CATALOGUE, directory_total=count, matches=len(rows), page=args.page,
                    returned=len(page), next_page=args.page + 1 if more else None, paging_finished=not more,
                    unknown_facility_excluded=unknown, note=note)
        if not page:
            raise InvalidInput(f"No matching records on this page. {unknown} places lack the requested facility data.")
        if args.format == "geojson":
            return geojson_envelope([{"type": "Feature", "id": r["OBJECTID"], "properties": r,
                                      "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                     for r in page], meta)
        return result_envelope(page, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, KeyError, TypeError, nzfetch.UnexpectedReply) as exc:
        return error_envelope(6, f"Invalid stopping place data: {exc}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = run(argv)
    if "--json" in argv or "--format=geojson" in argv or ("--format" in argv and "geojson" in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f'{LAYER} | catalogue {meta["latest_data"]} | retrieved {meta["retrieved_at"]}')
        print(f'{meta["returned"]} of {meta["matches"]} matches. Next page {meta["next_page"] or "none"}.')
        print(f'{meta["unknown_facility_excluded"]} excluded for missing facility data. {meta["note"]}')
        for row in data["results"]:
            print(f'{row["REST_AREA_NAME"] or "Unnamed"} | {row["REST_AREA_TYPE"]} | {row["ROAD_NAME"]} | '
                  f'{row["LG_NAME"]} | lon {row["longitude"]}, lat {row["latitude"]}')
            print("  " + ", ".join(f"{k.lower().replace('_', ' ')}: {row[k] if row[k] is not None else 'unknown'}"
                                   for k in ("SURFACE", *FLAGS, *COUNTS)))
        print(NOTICE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
