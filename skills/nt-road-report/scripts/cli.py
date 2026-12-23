#!/usr/bin/env python3
"""Read Northern Territory Government road obstruction listings."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Northern Territory Government"
URL = "https://roadreport.nt.gov.au/api/Obstruction/GetAll"
ACST = timezone(timedelta(hours=9, minutes=30))
TERMS = "Northern Territory Government copyright. Limited reuse under the Copyright Act 1968."
SCOPE = ("Reported obstructions only. Feed freshness unknown. Older listings may still apply. "
         "Absence does not establish access.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road", help="substring of the published road name")
    parser.add_argument("--restriction", help="exact restriction label, e.g. Road Closed")
    parser.add_argument("--limit", type=int, default=20, help="1–500 most recently updated records")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 500:
        raise InputError("--limit must be 1–500")
    for value in (args.road, args.restriction):
        if value is not None and not value.strip():
            raise InputError("filters cannot be blank")
    return args


def point(coords):
    if not isinstance(coords, list) or len(coords) != 2 or any(type(v) not in (int, float) for v in coords):
        raise ValueError("invalid road endpoint")
    lat, lon = coords
    if not -90 <= lat < 0 or not 0 < lon <= 180:
        raise ValueError("invalid endpoint coordinates")
    return [lon, lat]


def timestamp(value):
    # NT civil time has no seasonal offset changes.
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=ACST)


def record(item, now):
    if not isinstance(item, dict) or item["status"] != "CURRENT":
        raise ValueError("unrecognised obstruction status")
    if type(item["obstructionId"]) is not int or item["obstructionId"] <= 0:
        raise ValueError("invalid obstruction ID")
    row = {}
    for key in ("roadName", "restrictionType", "obstructionType", "locationComment", "comment"):
        value = item[key]
        if not isinstance(value, str) or (key != "comment" and not value.strip()):
            raise ValueError(f"invalid {key}")
        row[key] = value.strip() if value.strip() not in ("", "-") else None
        if key != "comment" and row[key] is None:
            raise ValueError(f"missing {key}")
    updated = timestamp(item["dateLastUpdated"])
    start = timestamp(item["dateFrom"])
    end = timestamp(item["dateTo"]) if item["dateTo"] is not None else None
    if updated > now + timedelta(minutes=5) or (end and end < start):
        raise ValueError("unexpected obstruction dates")
    row.update(id=item["obstructionId"], source_status=item["status"], updated=updated.isoformat(),
               date_from=start.isoformat(), date_to=end.isoformat() if end else None,
               update_older_than_24h=now - updated > timedelta(days=1),
               start_point=point(item["startPoint"]), end_point=point(item["endPoint"]))
    return row


def matches(row, args):
    if args.road and args.road.strip().casefold() not in row["roadName"].casefold():
        return False
    if args.restriction and args.restriction.strip().casefold() != row["restrictionType"].casefold():
        return False
    if not args.bbox:
        return True
    west, south, east, north = args.bbox
    return any(west <= x <= east and south <= y <= north for x, y in (row["start_point"], row["end_point"]))


def feature(row):
    points = [row["start_point"], row["end_point"]]
    geometry = (dict(type="Point", coordinates=points[0]) if points[0] == points[1]
                else dict(type="MultiPoint", coordinates=points))
    return dict(type="Feature", id=row["id"], geometry=geometry, properties=row)


def parse(data, args, now, meta):
    if (not isinstance(data, dict) or data["success"] is not True or data.get("message")
            or not isinstance(data["response"], list) or not data["response"]):
        raise ValueError("missing or unsuccessful obstruction response")
    if any(data.get(k) for k in ("next", "nextPage", "hasMore", "truncated")):
        raise ValueError("unexpected paging on GetAll")
    rows = [record(item, now) for item in data["response"]]
    if len({r["id"] for r in rows}) != len(rows) or data.get("total", len(rows)) != len(rows):
        raise ValueError("duplicate or incomplete records")
    found = sorted((r for r in rows if matches(r, args)), key=lambda r: r["updated"], reverse=True)
    meta.update(latest_data=max(r["updated"] for r in rows), feed_count=len(rows),
                time_zone="Australia/Darwin (ACST, UTC+09:30 assumed)", scope=SCOPE,
                total_matches=len(found), returned=min(args.limit, len(found)),
                truncated=len(found) > args.limit, paging_complete=True)
    if not found:
        raise InputError("No matching obstruction listed. Road access unknown.")
    if args.format == "geojson":
        return geojson_envelope([feature(r) for r in found[:args.limit]], meta)
    return result_envelope(found[:args.limit], meta)


def display(result):
    meta = result["meta"]
    print(f"{OWNER} · {URL} · retrieved {meta['retrieved_at']}")
    print(f"Latest record in feed {meta['latest_data']} · {meta['time_zone']}")
    print(f"{meta['returned']} of {meta['total_matches']} matches in full feed. {SCOPE}")
    for r in result["results"]:
        print(f"#{r['id']} {r['roadName']} · {r['restrictionType']} · {r['obstructionType']}")
        print(f"  {r['locationComment']}")
        if r["comment"]:
            print("  Source comment:", r["comment"])
        print(f"  From {r['date_from']} to {r['date_to'] or 'unknown'}")
        print("  Updated", r["updated"], "(over 24 hours ago)" if r["update_older_than_24h"] else "")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = any(v in ("--json", "--format") or v.startswith("--format=") for v in argv)
    meta = provenance(URL, OWNER, licence=TERMS)
    retry = None
    try:
        args = arguments(argv)
        data = nzfetch.fetch_json(URL, timeout=10, max_bytes=4_000_000, allowed_hosts={"roadreport.nt.gov.au"})
        now = datetime.now(ACST)
        meta = provenance(URL, OWNER, licence=TERMS, retrieved_at=now.isoformat())
        result = parse(data, args, now, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"Road Report request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        code, message = 6, f"invalid Road Report response: {exc}"
    else:
        if machine:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
