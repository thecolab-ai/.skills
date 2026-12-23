#!/usr/bin/env python3
"""Read NZTA EVRoam connector status groups and station details."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

LAYER = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/EV_Roam_charging_stations/FeatureServer/0"
QUERY = LAYER + "/query?where=1%3D1&"
IDS = QUERY + "returnIdsOnly=true&f=json"
POINTS = QUERY + "outFields=*&returnGeometry=false&f=json"
NOTICE = ("Reported equipment status only. Occupancy, individual observation times and prices unknown. "
          "Operative does not mean vacant.")
GROUP = re.compile(r"\{(AC|DC), ([0-9]+(?:\.[0-9]+)?) kW, ([^{},]+), "
                   r"Status: (Operative|Inoperative|Unknown), Count:([1-9][0-9]*)\}")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"services.arcgis.com"}, timeout=10, max_bytes=2_000_000)
    require(isinstance(data, dict) and "error" not in data, "Invalid ArcGIS response or service error")
    require(data.get("exceededTransferLimit", False) is False, "Partial ArcGIS response")
    return data


def connectors(text, expected):
    require(type(expected) is int and expected > 0, "Invalid connector total")
    require(isinstance(text, str), "Missing connectorsList")
    groups = []
    pos = 0
    while True:
        match = GROUP.match(text, pos)
        require(match, "Unknown connector format or status")
        current, power, plug, state, count = match.groups()
        require(0 < float(power) < float("inf") and plug.strip(), "Invalid kW or plug")
        groups.append(dict(current=current, kw=float(power), plug=plug, operating_status=state,
                           count=int(count)))
        pos = match.end()
        if pos == len(text):
            break
        require(text[pos] == ",", "Invalid group separator")
        pos += 1
    require(sum(g["count"] for g in groups) == expected, "Connector total mismatch")
    return groups


def station(a):
    row = {}
    for key in ("name", "address", "operator", "owner", "maxTimeLimit"):
        require(isinstance(a[key], str) and a[key].strip(), f"Missing {key}")
        row[key] = a[key]
    for key in ("hasCarparkCost", "hasChargingCost", "is24Hours"):
        require(a[key] in ("True", "False"), f"Invalid {key}")
        row[key] = a[key] == "True"
    require(type(a["carParkCount"]) is int and a["carParkCount"] >= 0, "Invalid parking count")
    x, y = a["longitude"], a["latitude"]
    require((165 < x <= 180 or -180 <= x < -175) and -49 < y < -33, "Invalid NZ coordinates")
    return dict(row, longitude=x, latitude=y, carParkCount=a["carParkCount"],
                numberOfConnectors=a["numberOfConnectors"],
                connectors=connectors(a["connectorsList"], a["numberOfConnectors"]))


def inventory():
    layer = fetch(LAYER + "?f=json")
    stamp = layer["editingInfo"]["dataLastEditDate"]
    require(type(stamp) is int, "Missing layer edit timestamp")
    updated = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    age = datetime.now(timezone.utc) - updated
    require(timedelta(minutes=-5) <= age <= timedelta(days=1),
            f"Stale or future EVRoam layer edit {updated.isoformat()}")
    ids = fetch(IDS)["objectIds"]
    require(isinstance(ids, list) and ids and all(type(i) is int for i in ids)
            and len(set(ids)) == len(ids), "Missing or duplicate object IDs")
    features = fetch(POINTS)["features"]
    require(len(features) == len(ids) and {f["attributes"]["OBJECTID"] for f in features} == set(ids),
            "Partial or changing inventory, object IDs differ")
    return [station(f["attributes"]) for f in features], updated.isoformat().replace("+00:00", "Z")


def meta():
    return provenance(POINTS, "NZ Transport Agency Waka Kotahi", licence="CC BY 4.0")


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="substring of site name, operator or address")
    parser.add_argument("--plug", help="exact connector name, e.g. CHAdeMO")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        if any(v is not None and not v.strip() for v in (args.query, args.plug)):
            raise InvalidInput("Supply non-empty filters")
        rows, latest = inventory()
        total = len(rows)
        if args.plug:
            plug = args.plug.strip().casefold()
            rows = [r for r in rows if any(g["plug"].casefold() == plug for g in r["connectors"])]
            if not rows:
                raise InvalidInput("Unrecognised plug name. Omit --plug to see source labels.")
        if args.query:
            needle = args.query.strip().casefold()
            rows = [r for r in rows if any(needle in r[k].casefold() for k in ("name", "address", "operator"))]
            if not rows:
                raise InvalidInput("No matching EVRoam site for these filters")
        if args.bbox:
            west, south, east, north = args.bbox
            rows = [r for r in rows if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
        info = dict(meta(), id_source_url=IDS, layer_url=LAYER, source_count=total,
                    matched_sites=len(rows), paging_complete=True, latest_data=latest,
                    notice=NOTICE, time_limit_unit="unspecified")
        if args.format == "geojson":
            features = []
            for row in rows:
                coords = [row.pop("longitude"), row.pop("latitude")]
                features.append({"type": "Feature", "properties": row,
                                 "geometry": {"type": "Point", "coordinates": coords}})
            return geojson_envelope(features, info)
        return result_envelope(rows, info)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify EVRoam data: {exc}", meta())


def show(data):
    info = data["meta"]
    print(f"NZTA EVRoam | {info['source_url']} | retrieved {info['retrieved_at']}")
    print(f"{info['matched_sites']} of {info['source_count']} sites | layer edit {info['latest_data']}")
    print(NOTICE)
    for r in data["results"]:
        print(f"\n{r['name']} | {r['operator']} | {r['address']} | {r['longitude']}, {r['latitude']}")
        print(f"  24 hours: {r['is24Hours']} | parks: {r['carParkCount']} | "
              f"limit (unit unspecified): {r['maxTimeLimit']}")
        print(f"  Cost flags for charging: {r['hasChargingCost']}, parking: {r['hasCarparkCost']}")
        for g in r["connectors"]:
            print(f"  {g['count']} × {g['plug']} {g['current']} {g['kw']:g} kW | {g['operating_status']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv or "--format=geojson" in argv or "geojson" in argv and "--format" in argv:
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        show(data)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
