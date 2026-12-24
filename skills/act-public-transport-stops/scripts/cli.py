#!/usr/bin/env python3
"""Read the dated Transport Canberra Stop map layer from ACTmapi."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/Transport_Canberra_Stop/FeatureServer/0"
OWNER = "Transport Canberra Stop from ACTmapi ©Australian Capital Territory"
LICENCE = ("CC BY 4.0. Filtered and reformatted. ACTmapi terms and disclaimer: "
           "https://www.actmapi.act.gov.au/terms-and-conditions")
NOTICE = ("Dated GTFS extract. Potentially stale. Current operations, boarding access and stop locations "
          "unconfirmed. Missing wheelchair labels mean unknown. Accuracy and completeness are not guaranteed.")
FIELDS = "OBJECTID,STOP_ID,STOP_CODE,STOP_NAME,STOP_TYPE,LOCATION_TYPE,WHEELCHAIR_BOARDING,DATE_GTFS_EXTRACTED"
TYPES = {"bus": "Bus Only", "school": "School Bus Only", "both": "Bus and School Bus", "rail": "Light Rail Only"}
SIZE = 2000


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def query(**options):
    url = URL + "/query?" + urlencode(dict(where="1=1", **options, f="json"))
    data = nzfetch.fetch_json(url, allowed_hosts={"services1.arcgis.com"}, max_bytes=2000000, timeout=20)
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("ArcGIS did not return a stop layer")
    return data


def record(feature):
    a = feature["attributes"]
    x, y = feature["geometry"]["x"], feature["geometry"]["y"]
    if (type(x) not in (int, float) or type(y) not in (int, float)
            or not (148 < x < 150 and -36 < y < -35)):
        raise ValueError("Invalid stop point")
    if (not all(isinstance(a[k], str) and a[k].strip() for k in ("STOP_ID", "STOP_NAME", "STOP_CODE"))
            or a["STOP_TYPE"] not in TYPES.values() or a["LOCATION_TYPE"] != "Stop"):
        raise ValueError("Missing or unexpected stop fields")
    wheelchair = a["WHEELCHAIR_BOARDING"]
    if wheelchair is not None and not isinstance(wheelchair, str):
        raise ValueError("Unexpected boarding label")
    return dict(stop_id=a["STOP_ID"], stop_code=a["STOP_CODE"], name=a["STOP_NAME"],
                stop_type=a["STOP_TYPE"], wheelchair_boarding=(wheelchair or "").strip() or None,
                longitude=x, latitude=y)


def download():
    index = query(returnIdsOnly="true")
    ids = index["objectIds"]
    if (index["objectIdFieldName"] != "OBJECTID" or index.get("exceededTransferLimit")
            or not isinstance(ids, list) or not 0 < len(ids) <= SIZE * 10
            or not all(type(v) is int for v in ids) or len(set(ids)) != len(ids)):
        raise ValueError("Invalid or truncated stop ID index")
    ids = sorted(ids)
    rows, stamps = [], set()
    for offset in range(0, len(ids), SIZE):
        page = query(outFields=FIELDS, outSR=4326, orderByFields="OBJECTID",
                     resultOffset=offset, resultRecordCount=SIZE)
        features = page["features"]
        if (page["spatialReference"]["wkid"] != 4326 or not isinstance(features, list)
                or page.get("exceededTransferLimit", False) is not (offset + SIZE < len(ids))
                or [f["attributes"]["OBJECTID"] for f in features] != ids[offset:offset + SIZE]):
            raise ValueError("Incomplete, changed or repeated page")
        for feature in features:
            rows.append(record(feature))
            stamps.add(feature["attributes"]["DATE_GTFS_EXTRACTED"])
    ms, = stamps
    if type(ms) is not int or ms < 1_000_000_000_000 or len(set(r["stop_id"] for r in rows)) != len(rows):
        raise ValueError("Unknown GTFS timestamp or duplicate stop ID")
    stamp = datetime.fromtimestamp(ms / 1000, timezone.utc)
    if stamp > datetime.now(timezone.utc):
        raise ValueError("Future GTFS extract")
    return rows, stamp.isoformat()


def matches(r, args):
    if args.stop_id and r["stop_id"] != args.stop_id:
        return False
    if args.name and args.name.casefold() not in r["name"].casefold():
        return False
    if args.kind and TYPES[args.kind] != r["stop_type"]:
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= r["longitude"] <= e and s <= r["latitude"] <= n
    return True


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", type=str.strip)
    parser.add_argument("--stop-id", type=str.strip)
    parser.add_argument("--kind", choices=TYPES, help="exact map category, bus and school mean exclusive")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        if args.name == "" or args.stop_id == "":
            raise Invalid("Supply nonblank filters")
        rows, stamp = download()
        found = [r for r in rows if matches(r, args)]
        if not found:
            raise Invalid("No matching stop in this extract. Current service unknown.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total=len(rows), returned=len(found), paging_complete=True, warning=NOTICE,
                    coordinates="WGS84 longitude, latitude in decimal degrees")
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", id=r["stop_id"], properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in found], meta)
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Transport Canberra Stop layer: {exc}", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, LICENCE, sep=" | ")
        print(f"GTFS extracted {m['latest_data']} | retrieved {m['retrieved_at']} | {m['returned']} of {m['total']} stops")
        print(NOTICE, m["coordinates"])
        for r in data["results"]:
            print(r["name"], r["stop_type"], "ID " + r["stop_id"], "code " + r["stop_code"],
                  r["longitude"], r["latitude"], "wheelchair boarding " + (r["wheelchair_boarding"] or "unknown"), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
