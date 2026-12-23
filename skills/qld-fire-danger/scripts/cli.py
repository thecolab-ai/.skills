#!/usr/bin/env python3
"""Read fire danger forecasts from the Queensland Fire Department map."""
import argparse
import json
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = ("https://services1.arcgis.com/vkTwD8kHw2woKBqV/arcgis/rest/services/"
          "BOM_Fire_Danger_Ratings_Public_View_/FeatureServer/0/query"
          "?where=1%3D1&outFields=*&returnGeometry=false&f=json")
PUBLISHER = "Queensland Fire Department"
LICENCE = "Personal or internal non-commercial use only, no redistribution"
ZONE = "AEST (UTC+10)"
AEST = timezone(timedelta(hours=10))
NOTICE = ("Forecasts may change or start tomorrow. Use only the dates shown. "
          "Map processing time is distinct from forecast issue time, which is unknown. "
          "Fire bans and current conditions are outside this forecast.")
RATINGS = {"No Rating", "Moderate", "High", "Extreme", "Catastrophic"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_time(value):
    if type(value) is not int:
        raise ValueError("Expected an ArcGIS timestamp in milliseconds")
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=value)).astimezone(AEST)


def parse_district(attrs, now):
    name = attrs["Area_Name"]
    if not isinstance(name, str) or not name.strip() or "\ufffd" in name:
        raise ValueError("Missing or damaged district label")
    stamp = local_time(attrs["FMETimeStamp"])
    if not timedelta(minutes=-5) <= now - stamp <= timedelta(hours=2):
        raise ValueError(f"Stale or future QFD map update {stamp.isoformat()}")
    today = now.astimezone(AEST).date()
    rows = []
    first = local_time(attrs["Date1"]).date()
    if first not in (today, today + timedelta(days=1)):
        raise ValueError("Forecast starts outside today or tomorrow in Queensland")
    for day in range(1, 5):
        start = local_time(attrs[f"Date{day}"])
        rating = attrs[f"Day{day}"]
        if rating not in RATINGS or start.time() != time.min or start.date() != first + timedelta(days=day-1):
            raise ValueError("Missing or invalid forecast date or fire danger rating")
        rows.append(dict(district=name.strip(), date=start.date().isoformat(),
                         fire_danger=rating, map_processed=stamp.isoformat()))
    return rows


def parse_feed(data, now):
    if (not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False
            or "next" in data or data.get("links") or data.get("objectIdFieldName") != "OBJECTID"
            or not isinstance(data.get("features"), list) or len(data["features"]) != 14):
        raise ValueError("Expected one complete QFD response covering 14 districts")
    ids, names = set(), set()
    rows = []
    for feature in data["features"]:
        attrs = feature["attributes"]
        if type(attrs["OBJECTID"]) is not int:
            raise ValueError("Invalid district object identifier")
        district = parse_district(attrs, now)
        names.add(district[0]["district"].casefold())
        ids.add(attrs["OBJECTID"])
        rows.extend(district)
    if len(names) != 14 or len(ids) != 14 or len({r["date"] for r in rows}) != 4:
        raise ValueError("Duplicate districts or inconsistent forecast dates")
    stamps = [local_time(f["attributes"]["FMETimeStamp"]) for f in data["features"]]
    if max(stamps) - min(stamps) > timedelta(minutes=1):
        raise ValueError("Mixed QFD map updates")
    return max(stamps).isoformat(), rows


def lookup(args):
    if args.date is not None:
        try:
            if date.fromisoformat(args.date).isoformat() != args.date:
                raise ValueError
        except ValueError:
            raise InputError("Expected local date YYYY-MM-DD")
    data = nzfetch.fetch_json(SOURCE, timeout=10, allowed_hosts={"services1.arcgis.com"}, max_bytes=200000)
    try:
        updated, rows = parse_feed(data, datetime.now(timezone.utc))
    except (KeyError, TypeError) as exc:
        raise ValueError("Changed QFD forecast fields") from exc
    days = sorted({row["date"] for row in rows})
    if args.date is not None and args.date not in days:
        raise InputError(f"Date outside published range {days[0]} to {days[-1]}")
    selected = [r for r in rows if (args.date is None or r["date"] == args.date) and
                (args.district is None or r["district"].casefold() == args.district.strip().casefold())]
    if not selected:
        raise InputError("Unknown district. Omit --district to list QFD labels.")
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=updated)
    meta.update(time_zone=ZONE, forecast_dates=days, feed_total=len(rows), returned=len(selected),
                paging_complete=True, warning=NOTICE, districts=14,
                attribution=f"© State of Queensland ({PUBLISHER}). © Bureau of Meteorology. {LICENCE}. {SOURCE}")
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--district", help="exact QFD district name")
    parser.add_argument("--date", help="local YYYY-MM-DD (default all published dates)")
    parser.add_argument("--json", action="store_true")
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    meta = payload["meta"]
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(meta["attribution"])
        print(f"Map processed {meta['latest_data']} | retrieved {meta['retrieved_at']} | {ZONE}")
        print(f"{meta['returned']} of {meta['feed_total']} district days (one feed) | {' '.join(meta['forecast_dates'])}")
        print(NOTICE)
        for row in payload["results"]:
            print(f"{row['date']}  {row['district']}  {row['fire_danger']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
