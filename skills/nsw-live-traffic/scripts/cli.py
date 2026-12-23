#!/usr/bin/env python3
"""Read one incident or roadwork snapshot from Live Traffic NSW."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.livetraffic.com/traffic/hazards/"
LAYERS = {"incidents": "Incident", "roadworks": "Roadwork"}
OWNER = "Transport for NSW"
LICENCE = "CC BY 4.0"
ROAD = "mainStreet suburb region locationQualifier crossStreet secondLocation"
LANE = "affectedDirection extent closedLanes numberOfLanes description roadType"
PERIOD = "fromDay toDay startTime finishTime direction roadextent roadtype closureType"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("layer", choices=LAYERS)
    parser.add_argument("--road", help="main road name contains this text")
    parser.add_argument("--suburb", help="published suburb contains this text")
    parser.add_argument("--limit", type=int, default=10, help="1–100 most recently updated matches")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100:
        raise InputError("--limit must be 1–100")
    for value in (args.road, args.suburb):
        if value is not None and not value.strip():
            raise InputError("road and suburb searches cannot be blank")
    return args


def instant(ms):
    if type(ms) is not int or not 1_000_000_000_000 <= ms < 10_000_000_000_000:
        raise ValueError("expected epoch milliseconds")
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat().replace("+00:00", "Z")


def strings(obj, keys):
    result = {key: obj[key] for key in keys.split()}
    if not all(isinstance(value, str) for value in result.values()):
        raise ValueError("expected text in traffic details")
    return result


def entries(obj, key):
    values = obj[key]
    if not isinstance(values, list) or not all(isinstance(item, dict) for item in values):
        raise ValueError(f"invalid {key} list")
    return values


def parse_feature(feature, published):
    ident = feature["id"]
    geom = feature["geometry"]
    if (feature["type"] != "Feature" or geom["type"] != "Point"
            or type(ident) not in (int, float) or ident <= 0 or int(ident) != ident):
        raise ValueError("invalid feature or id")
    lon, lat = geom["coordinates"]
    if (type(lon) not in (float, int) or type(lat) not in (float, int)
            or not -180 <= lon <= 180 or not -90 <= lat <= 90):
        raise ValueError("invalid point")
    p = feature["properties"]
    row = strings(p, "displayName mainCategory incidentKind")
    row.update(id=int(ident), longitude=lon, latitude=lat, updated_utc=instant(p["lastUpdated"]))
    if not row["displayName"].strip() or p["lastUpdated"] > published + 60000:
        raise ValueError("missing event name or future update")
    for key in ("ended", "impactingNetwork"):
        if type(p[key]) is not bool:
            raise ValueError(f"invalid {key}")
        row[key] = p[key]
    if p["incidentKind"] == "Planned" or "start" in p or "end" in p:
        row["start_utc"] = instant(p["start"])
        if type(p["hideEndDate"]) is not bool:
            raise ValueError("invalid end visibility")
        if not p["hideEndDate"]:
            row["end_utc"] = instant(p["end"])
    row["periods"] = [strings(item, PERIOD) for item in entries(p, "periods")]
    row["roads"] = []
    for location in entries(p, "roads"):
        road = strings(location, ROAD)
        if not road["mainStreet"].strip() or not road["suburb"].strip():
            raise ValueError("missing road or suburb")
        road["impactedLanes"] = [strings(lane, LANE) for lane in entries(location, "impactedLanes")]
        row["roads"].append(road)
    if not row["roads"]:
        raise ValueError("event without a road")
    return row


def matches(row, args):
    if args.bbox:
        west, south, east, north = args.bbox
        if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
            return False
    return any((args.road or "").strip().casefold() in r["mainStreet"].casefold()
               and (args.suburb or "").strip().casefold() in r["suburb"].casefold()
               for r in row["roads"])


def select(data, args, meta, now):
    if (not isinstance(data, dict) or data["type"] != "FeatureCollection"
            or data["layerName"] != LAYERS[args.layer] or data["rights"]["copyright"] != OWNER
            or data["rights"]["licence"] != "https://opendata.transport.nsw.gov.au/dataset/live-traffic-hazards"):
        raise ValueError("unexpected layer or rights")
    if any(data.get(k) for k in ("next", "nextPage", "hasMore", "exceededTransferLimit")):
        raise ValueError("unexpected paging in snapshot")
    published = data["lastPublished"]
    meta["latest_data"] = instant(published)
    if not -60 <= now - published / 1000 <= 900:
        raise ValueError("feed is over 15 minutes old or dated in the future")
    features = entries(data, "features")
    if not features or data.get("totalFeatures", len(features)) != len(features):
        raise ValueError("empty or incomplete snapshot")
    rows = [parse_feature(f, published) for f in features]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate event id")
    found = [r for r in rows if not r["ended"] and matches(r, args)]
    found.sort(key=lambda r: datetime.fromisoformat(r["updated_utc"].replace("Z", "+00:00")), reverse=True)
    meta.update(feed_count=len(rows), ended_excluded=sum(r["ended"] for r in rows),
                paging_complete=True, total_matches=len(found), returned=min(args.limit, len(found)),
                truncated=len(found) > args.limit,
                scope="Listed, excluding ended events. Includes future work. Road conditions unknown beyond these records.")
    if not found:
        raise InputError("No matching non-ended listings in this snapshot. Road conditions unknown.")
    return found[:args.limit]


def show_text(rows, meta):
    print(f"{OWNER} ({LICENCE}) {meta['source_url']}")
    print(f"Published {meta['latest_data']} · retrieved {meta['retrieved_at']}")
    print(f"{meta['returned']} of {meta['total_matches']} matches in full snapshot. {meta['scope']}")
    for row in rows:
        print(f"#{row['id']} {row['displayName']} ({row['incidentKind']}) · updated {row['updated_utc']}"
              f" · impactingNetwork={row['impactingNetwork']}")
        for road in row["roads"]:
            place = " ".join(road[k] for k in ("mainStreet", "locationQualifier", "crossStreet") if road[k])
            if road["secondLocation"]:
                place += " – " + road["secondLocation"]
            print(f"  {road['suburb']} ({road['region']}) · {place}")
            for lane in road["impactedLanes"]:
                print("   ", ", ".join(f"{k}={v}" for k, v in lane.items() if v))
        if "start_utc" in row:
            print(f"  From {row['start_utc']} to {row.get('end_utc', 'unknown')}")
        for period in row["periods"]:
            print("  Local schedule", ", ".join(f"{k}={v}" for k, v in period.items() if v and k != "closureType"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = any(v in ("--json", "--format=geojson", "--format=json", "--format") for v in argv)
    url = ROOT
    meta = provenance(url, OWNER)
    retry = None
    try:
        args = arguments(argv)
        url += LAYERS[args.layer].lower() + ".json"
        data = nzfetch.fetch_json(url, allowed_hosts={"www.livetraffic.com"}, timeout=10, max_bytes=8_000_000)
        now = datetime.now(timezone.utc)
        meta = provenance(url, OWNER, licence=LICENCE, retrieved_at=now.isoformat())
        rows = select(data, args, meta, now.timestamp())
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        meta = provenance(url, OWNER)
        retry = exc.retry_after
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message = f"source request failed: {exc}"
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        code, message = 6, f"unusable Live Traffic snapshot: {exc}"
    else:
        if args.format == "geojson":
            features = [{"type": "Feature", "id": r["id"], "properties": r,
                         "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                        for r in rows]
            print(json.dumps(geojson_envelope(features, meta)))
        elif machine:
            print(json.dumps(result_envelope(rows, meta)))
        else:
            show_text(rows, meta)
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(f"{message} ({meta['source_url']}, retrieved {meta['retrieved_at']})", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
