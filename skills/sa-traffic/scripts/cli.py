#!/usr/bin/env python3
"""Read Traffic SA roadworks and incidents by road or suburb."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Department for Infrastructure and Transport, South Australia"
URL = "https://maps.sa.gov.au/arcgis/rest/services/DPTIExtTransport/TrafficSAOpenData/MapServer/0"
ID = "ROADWORKS_AND_INCIDENTS_ID"
FIELDS = {ID: "id", "REC_TYPE": "type", "DESCRIPTION": "description", "LOCAL_ROAD": "road",
          "SIDE_STREET": "side_street", "SUBURB": "suburb", "START_DATE_STRING": "start",
          "END_DATE_STRING": "end", "TRAFFIC_DIR": "direction", "NO_LANES_CLOSED": "lanes_closed",
          "SPEED_LIMIT": "speed_limit"}
SCOPE = ("Listed windows only. Incident coverage is partial. Feed freshness and current restrictions "
         "are unknown. Listings can include future or expired work.")
ZONE = "South Australian local time assumed (Australia/Adelaide, ACST or ACDT)"
NO_MATCH = "No matching Traffic SA listing. Road conditions unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road", help="substring of local road name")
    parser.add_argument("--suburb", help="exact suburb")
    parser.add_argument("--limit", type=int, default=20, help="1–1000 listings")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 1000:
        raise InputError("--limit must be 1–1000")
    clauses = []
    for key in ("road", "suburb"):
        value = getattr(args, key)
        if value is None:
            continue
        value = value.strip()
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 .()'/-]{0,99}", value):
            raise InputError(f"invalid --{key} name")
        setattr(args, key, value)
        literal = value.upper().replace("'", "''")
        clauses.append(f"UPPER(LOCAL_ROAD) LIKE '%{literal}%'" if key == "road"
                       else f"UPPER(SUBURB) = '{literal}'")
    if not clauses:
        raise InputError("supply --road or --suburb")
    return args, " AND ".join(clauses)


def query(where, **params):
    url = URL + "/query?" + urlencode(dict(f="json", where=where, **params))
    data = nzfetch.fetch_json(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"maps.sa.gov.au"})
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS rejected or truncated the query")
    return data


def record(feature, args):
    attrs = feature["attributes"]
    row = {}
    for key, name in FIELDS.items():
        value = attrs[key]
        if value is not None and not isinstance(value, str):
            raise ValueError(f"invalid {key}")
        row[name] = (value or "").strip() or None
    if not all(row[k] for k in ("road", "id", "type", "description", "start")):
        raise ValueError("incomplete listing")
    if ((args.road and args.road.upper() not in row["road"].upper()) or
            (args.suburb and args.suburb.upper() != (row["suburb"] or "").upper())):
        raise ValueError("source ignored a name filter")
    pattern = "%a %d %b %Y %I:%M %p"
    start = datetime.strptime(row["start"], pattern)
    if row["end"] and datetime.strptime(row["end"], pattern) < start:
        raise ValueError("end before start")
    x, y = feature["geometry"]["x"], feature["geometry"]["y"]
    if any(type(v) not in (int, float) for v in (x, y)) or not (128 <= x <= 142 and -39 <= y <= -25):
        raise ValueError("unexpected SA point")
    row["point"] = [x, y]
    return row


def search(args, where):
    count = query(where, returnCountOnly="true")["count"]
    if type(count) is not int or count < 0:
        raise ValueError("invalid count")
    if count == 0:
        raise InputError(NO_MATCH)
    if count > 1000:
        raise InputError("more than 1000 listings, narrow the road or suburb")
    data = query(where, outFields=",".join(FIELDS), outSR=4326,
                 orderByFields=ID + " ASC", resultRecordCount=1000)
    if (data["spatialReference"]["wkid"] != 4326 or not isinstance(data["features"], list)
            or len(data["features"]) != count):
        raise ValueError("incomplete or changed ArcGIS response")
    rows = [record(f, args) for f in data["features"]]
    if len({r["id"] for r in rows}) != count:
        raise ValueError("duplicate IDs")
    if args.bbox:
        w, s, e, n = args.bbox
        rows = [r for r in rows if w <= r["point"][0] <= e and s <= r["point"][1] <= n]
    if not rows:
        raise InputError(NO_MATCH)
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    meta.update(source_count=count, paging_complete=True, total_matches=len(rows), scope=SCOPE,
                returned=min(args.limit, len(rows)), truncated=len(rows) > args.limit,
                time_zone=ZONE, numeric_speed_unit="km/h")
    rows = rows[:args.limit]
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", id=r["id"], properties=r,
                                      geometry=dict(type="Point", coordinates=r["point"])) for r in rows], meta)
    return result_envelope(rows, meta)


def display(result):
    meta = result["meta"]
    print(f"{OWNER} · CC BY 4.0 · {URL} · retrieved {meta['retrieved_at']}")
    print(f"{meta['returned']} of {meta['total_matches']} matches. Full query read. {SCOPE}")
    print(ZONE + ". Numeric speeds in km/h.")
    for row in result["results"]:
        r = {k: v or "unknown" for k, v in row.items()}
        print("{type} #{id} · {road} near {side_street}, {suburb} · {description}".format(**r))
        print("  {start} to {end} · {direction} · lanes closed: {lanes_closed} · speed: {speed_limit}".format(**r))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = any(v in ("--json", "--format") or v.startswith("--format=") for v in argv)
    retry = None
    try:
        result = search(*arguments(argv))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"Traffic SA request failed: {exc}", exc.retry_after
        if code == 4:
            message += ". Access may require an Australian connection."
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        code, message = 6, f"invalid Traffic SA response: {exc}"
    else:
        if machine:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
