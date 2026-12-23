#!/usr/bin/env python3
"""Read the Nelson and Tasman councils' shared local road disruption map."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

LAYER = "https://services1.arcgis.com/ysqWABlYAPsirBVh/arcgis/rest/services/RAMMWFS_LocalRoadClosures_NCCTDC_public_view/FeatureServer/0"
MAP = "https://tdc.maps.arcgis.com/apps/instant/basic/index.html?appid=727c983d6f3148cbbd79118345032180"
OWNER = "Tasman District Council and Nelson City Council"
FIELDS = "OBJECTID,Location,Status,Type,Date,Description,Notes,UpdatedDate_UTC"
WARNING = ("Local road notices include past and future dates. A map refresh does not confirm "
           "current access. No match cannot establish that a road is open.")
LIMIT = 500


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def words(value):
    text = unicodedata.normalize("NFD", value.casefold())
    return set(re.findall("[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


def request(params):
    data = nzfetch.fetch_json(LAYER + "/query?" + urlencode(params), allowed_hosts={"services1.arcgis.com"},
                              timeout=12, max_bytes=4_000_000)
    if not isinstance(data, dict):
        raise ValueError("Invalid ArcGIS response")
    if "error" in data:
        code = data["error"].get("code")
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS refused access ({code})")
        raise ValueError(f"ArcGIS query failed ({code})")
    return data


def check_geometry(geometry):
    coords = geometry["coordinates"]
    if geometry["type"] not in ("LineString", "MultiLineString") or not coords:
        raise ValueError("Missing or unexpected local road geometry")
    for line in [coords] if geometry["type"] == "LineString" else coords:
        if not isinstance(line, list) or len(line) < 2:
            raise ValueError("Incomplete road line")
        for lon, lat in line:
            if not all(type(v) in (float, int) and math.isfinite(v) for v in (lon, lat)):
                raise ValueError("Invalid coordinate")
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                raise ValueError("Expected longitude and latitude in degrees")


def parse(feature, now):
    row = feature["properties"]
    oid = row["OBJECTID"]
    if feature["type"] != "Feature" or type(oid) is not int or oid < 1 or feature["id"] != oid:
        raise ValueError("Invalid road notice identifier")
    check_geometry(feature["geometry"])
    for key in FIELDS.split(",")[1:]:
        value = row[key]
        if key in ("Description", "Notes") and value is None:
            continue
        if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"Missing or invalid {key}")
    stamp = row["UpdatedDate_UTC"]
    if not re.fullmatch(r"\d{14}(?:\.\d{1,7})?", stamp):
        raise ValueError("Unexpected RAMM update format")
    updated = datetime.strptime(stamp[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    if not timedelta(0) <= now - updated <= timedelta(minutes=90):
        raise ValueError(f"Stale or future road feed refresh {stamp} UTC")
    day = datetime.strptime(row["Date"], "%d/%m/%Y").date()
    today = now.astimezone(NZ).date()
    relation = "future" if day > today else "past" if day < today else "today"
    props = {"object_id": oid, "location": row["Location"], "restriction": row["Status"],
             "type": row["Type"], "date": day.isoformat(), "date_relative_to_nz_today": relation,
             "description": row["Description"], "notes": row["Notes"],
             "feed_updated_utc": updated.strftime("%Y-%m-%dT%H:%M:%S") + stamp[14:] + "Z"}
    return {"type": "Feature", "geometry": feature["geometry"], "properties": props}


def lookup(args):
    tokens = words(args.road) if args.road is not None else set()
    if args.road is not None and not tokens:
        raise InputError("Supply words from the road name")
    query = {"where": "1=1"}
    if args.bbox:
        query.update(inSR=4326, geometryType="esriGeometryEnvelope", spatialRel="esriSpatialRelIntersects",
                     geometry=",".join(map(str, args.bbox)))
    count = request(dict(query, returnCountOnly="true", f="json"))["count"]
    if type(count) is not int or not 1 <= count <= LIMIT:
        if args.bbox and type(count) is int and count == 0:
            raise InputError("No map entries intersect this box. " + WARNING)
        raise ValueError("Empty or unexpectedly large road layer. Access unknown.")
    page = request(dict(query, outFields=FIELDS, returnGeometry="true", outSR=4326, orderByFields="OBJECTID",
                        resultRecordCount=LIMIT, f="geojson"))
    if (page["type"] != "FeatureCollection" or page.get("exceededTransferLimit")
            or page["crs"]["properties"]["name"] != "EPSG:4326"
            or not isinstance(page["features"], list) or len(page["features"]) != count):
        raise ValueError("Incomplete or changed road map response")
    now = datetime.now(timezone.utc)
    features = [parse(f, now) for f in page["features"]]
    if len({f["properties"]["object_id"] for f in features}) != count:
        raise ValueError("Repeated road notice identifier")
    selected = [f for f in features if tokens <= words(f["properties"]["location"])]
    if not selected:
        raise InputError("No matching road in this selection. " + WARNING)
    rows = [f["properties"] for f in selected]
    meta = provenance(LAYER, OWNER, latest_data=max(r["feed_updated_utc"] for r in rows))
    meta.update(map_url=MAP, total_before_road_filter=count, returned=len(rows), paging_complete=True,
                warning=WARNING, date_zone="Pacific/Auckland")
    return geojson_envelope(selected, meta) if args.format == "geojson" else result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road", help="match all words in the location")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a.split("=")[0] == "--format" for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(LAYER, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['returned']}/{meta['total_before_road_filter']} notices, all pages read")
        print(f"{LAYER}\nRetrieved {meta['retrieved_at']} | Dates in Pacific/Auckland\n{WARNING}")
        for row in data["results"]:
            print(f"\n{row['location']} | {row['date']} ({row['date_relative_to_nz_today']})")
            print(f"{row['restriction']} | {row['type']} | Feed updated {row['feed_updated_utc']}")
            for key in ("description", "notes"):
                if row[key]:
                    print(f"{key}: {row[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
