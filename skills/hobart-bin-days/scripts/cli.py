#!/usr/bin/env python3
"""Read City of Hobart bin collection map dates at a WGS84 point."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services1.arcgis.com"
URL = "https://services1.arcgis.com/NHqdsnvwfSTg42I8/arcgis/rest/services/Waste_Collection_Service/FeatureServer"
CALENDAR = "https://www.hobartcity.com.au/Services/Waste-and-recycling/When-is-my-bin-collected"
OWNER = "City of Hobart"
LAYERS = ["Garbage Collection", "Recycling Collection", "Green Waste Collection"]
FIELDS = "OBJECTID,Collection_Day,Next_Collection_Date,Forward_Collection_Date"
NOTICE = ("Map dates in Australia/Hobart. Listed days can have passed. Keep all boundary matches. "
          "Missing layers mean unknown. Property coverage, changes and actual collection unconfirmed.")
CHRISTMAS = ("Do not use the 25 December map date. Check the council holiday notice for the replacement date.")
DEC_2026 = ("The notice checked on 23 December 2026 UTC moves Friday 25 December collections to Saturday "
            "26 December. The notice gives weekdays and dates without a year. Verify at the council link.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--point", required=True, metavar="LON,LAT", help="WGS84 longitude,latitude in decimal degrees")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        lon, lat = map(float, args.point.split(","))
    except ValueError:
        p.error("expected a point as longitude,latitude")
    if not (147 < lon < 148 and -43.2 < lat < -42.6):
        p.error("provide a point near Hobart in longitude,latitude order")
    args.point = f"{lon},{lat}"
    return args


def instant(ms):
    if type(ms) is not int:
        raise ValueError("invalid map timestamp")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def dated(day, today):
    label = "past" if day < today else "today" if day == today else "future"
    result = dict(map_date=day.isoformat(), relative_to_today=label)
    if (day.month, day.day) == (12, 25):
        result["exception"] = CHRISTMAS + (" " + DEC_2026 if day.year == 2026 else "")
    return result


def schedule(attrs, index, stamp, now):
    weekday = attrs["Collection_Day"]
    week = attrs["Collection_Week"] if index else None
    if index and (type(week) is not int or week not in (1, 2)):
        raise ValueError("unknown collection week")
    first, second = [instant(attrs[k]).astimezone(now.tzinfo).date()
                     for k in ("Next_Collection_Date", "Forward_Collection_Date")]
    if (weekday != first.strftime("%A") or weekday != second.strftime("%A")
            or second <= first or (second - now.date()).days > 35):
        raise ValueError("stale or inconsistent map dates")
    return dict(layer=LAYERS[index], edited_utc=stamp.isoformat(), weekday=weekday, week=week,
                listed_next=dated(first, now.date()), listed_forward=dated(second, now.date()))


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)

    def target(value):
        parts = urlsplit(value)
        query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
        port = 443 if parts.port is None else parts.port
        return parts.scheme, parts.hostname, port, unquote(parts.path).rstrip("/"), query

    if target(final) != target(url):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and any(k in data for k in ("next", "nextPage", "nextRecord", "resultPaginationToken")):
        raise ValueError("Unexpected ArcGIS continuation")
    return data


# ArcGIS omits fields and spatial metadata on these empty feature sets.
def verify_empty(data):
    if (data != {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "",
                 "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []}
            or data["uniqueIdField"]["isSystemMaintained"] is not True):
        raise ValueError("Unrecognised empty feature set")


def fetch(path, **params):
    url = URL + path + "?" + urlencode(dict(f="json", **params))
    data = fetch_json(url, timeout=15, allowed_hosts=[HOST], max_bytes=1000000)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS error or truncated response")
    return data


def lookup(args):
    now = datetime.now(ZoneInfo("Australia/Hobart"))
    layers = fetch("/layers")["layers"]
    if not isinstance(layers, list) or [r["name"] for r in layers] != LAYERS:
        raise ValueError("changed collection layers")
    results, counts, stamps, skipped = [], {}, [], {}
    for index, layer in enumerate(layers):
        stamp = instant(layer["editingInfo"]["dataLastEditDate"])
        if layer["id"] != index or stamp > now:
            raise ValueError("changed or future collection layer")
        stamps.append(stamp)
        fields = FIELDS + (",Collection_Week" if index else "")
        data = fetch(f"/{index}/query", geometry=args.point, geometryType="esriGeometryPoint", inSR=4326,
                     spatialRel="esriSpatialRelIntersects", outFields=fields, returnGeometry="false")
        rows = data["features"]
        if not isinstance(rows, list):
            raise ValueError("invalid map response")
        if not rows:
            verify_empty(data)
        seen = set()
        for position, row in enumerate(rows, 1):
            attrs = row.get("attributes") if isinstance(row, dict) else None
            oid = attrs.get("OBJECTID") if isinstance(attrs, dict) else None
            if type(oid) is not int or oid <= 0:
                skipped[f"{layer['name']} row {position}"] = "missing or invalid zone ID"
                continue
            if oid in seen:
                raise ValueError("duplicate zone")
            seen.add(oid)
            try:
                entry = schedule(attrs, index, stamp, now)
            except (ValueError, KeyError, TypeError, OverflowError) as exc:
                skipped[f"{layer['name']} OBJECTID {oid}"] = str(exc)
                continue
            results.append(dict(entry, zone_id=oid))
        counts[LAYERS[index]] = len(rows)
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=max(stamps).isoformat())
    warning = NOTICE
    if skipped:
        if not results:
            raise ValueError(f"No verifiable schedules. Skipped {len(skipped)}: {', '.join(skipped)}")
        warning += " Partial results. Schedules for skipped zones are unknown."
    if not results:
        warning += " No collection zones listed at this point. Service unknown."
    if now - min(stamps) > timedelta(days=14) or any(
            row["listed_forward"]["relative_to_today"] == "past" for row in results):
        warning += " Stale map or elapsed dates. Next collection unknown."
    meta.update(total_count=sum(counts.values()), returned=len(results), layer_matches=counts, paging_finished=True,
                skipped=list(skipped), skipped_count=len(skipped), skip_reasons=skipped, partial=bool(skipped),
                missing_layers=[key for key, n in counts.items() if not n],
                ambiguous_layers=[key for key, n in counts.items() if n > 1],
                local_today=now.date().isoformat(), calendar=CALENDAR, warning=warning)
    return results, meta


def display(rows, meta):
    print(OWNER, URL)
    print(f"Retrieved {meta['retrieved_at']} | local date {meta['local_today']} | {len(rows)} of {meta['total_count']} matches")
    print(meta["warning"], CALENDAR)
    if meta["skipped_count"]:
        print(f"Partial results, skipped {meta['skipped_count']} zones")
        for label, reason in meta["skip_reasons"].items():
            print(f"  {label} | {reason}")
    for layer in meta["missing_layers"]:
        print(layer, "| unknown, no match")
    for row in rows:
        print(row["layer"], "zone", row["zone_id"], row["weekday"], "week " + str(row["week"]) if row["week"] else "",
              "| edited", row["edited_utc"])
        for key in ("listed_next", "listed_forward"):
            value = row[key]
            print("  Map", value["map_date"], value["relative_to_today"], value.get("exception", ""))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid bin data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
