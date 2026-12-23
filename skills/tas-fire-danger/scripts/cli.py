#!/usr/bin/env python3
"""Read fire danger forecasts from Tasmania Fire Service."""
import argparse
import json
import sys
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://www.fire.tas.gov.au/fire-danger-rating/summary/"
PUBLISHER = "Tasmania Fire Service"
LICENCE = "Personal non-commercial use only, no redistribution"
ZONE = "Australia/Hobart"
NOTICE = ("Forecasts may change or start tomorrow. Use only the dates shown. "
          "Fire bans and current conditions are outside this forecast.")
RATINGS = {"No Rating", "Moderate", "High", "Extreme", "Catastrophic"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_time(value, zone):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("Expected UTC forecast time")
    return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(zone)


def parse_period(period, zone):
    start = local_time(period["startTime"], zone)
    end = local_time(period["endTime"], zone)
    if start.time() != time.min or end.time() != time.min or end.date() != start.date() + timedelta(days=1):
        raise ValueError("Expected one Hobart calendar day")
    rating, index = period["fireDanger"], period["fireBehaviourIndex"]
    if rating not in RATINGS or not isinstance(index, str) or not index.isdecimal():
        raise ValueError("Unknown fire danger or index value")
    return dict(date=start.date().isoformat(), start=start.isoformat(), end=end.isoformat(),
                fire_danger=rating, fire_behaviour_index=int(index))


def parse_feed(html, now):
    # The list and map currently repeat the same embedded GeoJSON.
    maps = re.findall(r"window\.forecastGeojson\s*=\s*(.+?);\s*$", html, re.M)
    if not maps or len(set(maps)) != 1 or "</html>" not in html.lower() or "\ufffd" in html:
        raise ValueError("Missing, truncated or inconsistent TFS forecasts")
    data = json.loads(maps[0])
    if (data["type"] != "FeatureCollection" or "next" in data or data.get("links")
            or len(data["features"]) != 11):
        raise ValueError("Expected one complete forecast for 11 districts")
    zone = ZoneInfo(ZONE)
    issued = local_time(data["properties"]["issueTime"], zone)
    if not timedelta(minutes=-5) <= now - issued <= timedelta(hours=25):
        raise ValueError(f"Stale or future TFS forecast {issued.isoformat()}")
    today = now.astimezone(zone).date()
    ids, names = set(), set()
    rows = []
    first = None
    for feature in data["features"]:
        info = feature["properties"]
        name, code = info["DIST_NAME"], info["AAC"]
        if (feature["type"] != "Feature" or info["STATE_CODE"] != "TAS" or info["SOURCE"] != "BOM"
                or not isinstance(name, str) or not name.strip() or len(info["FORECAST"]) != 4
                or code != f"TAS_FW{info['DIST_NO']:03d}"):
            raise ValueError("Invalid district or missing forecast periods")
        ids.add(code)
        names.add(name.strip().casefold())
        for i, period in enumerate(info["FORECAST"]):
            row = parse_period(period, zone)
            day = date.fromisoformat(row["date"])
            if first is None:
                first = day
                if first not in (today, today + timedelta(days=1)):
                    raise ValueError("Forecast starts outside today or tomorrow in Tasmania")
            if day != first + timedelta(days=i) or period["index"] != str(i + 1):
                raise ValueError("Missing or inconsistent forecast dates")
            rows.append(dict(district=name.strip(), district_id=code, **row))
    if ids != {f"TAS_FW{i:03d}" for i in range(1, 12)} or len(names) != 11:
        raise ValueError("Missing or duplicate TFS district")
    return issued.isoformat(), rows


def lookup(args):
    if args.date is not None:
        try:
            if date.fromisoformat(args.date).isoformat() != args.date:
                raise ValueError
        except ValueError:
            raise InputError("Expected local date YYYY-MM-DD")
    html = nzfetch.fetch_text(SOURCE, timeout=15, allowed_hosts={"www.fire.tas.gov.au"}, max_bytes=3000000)
    try:
        updated, rows = parse_feed(html, datetime.now(timezone.utc))
    except (KeyError, TypeError, RecursionError) as exc:
        raise ValueError("Unexpected TFS forecast structure") from exc
    days = sorted({row["date"] for row in rows})
    if args.date is not None and args.date not in days:
        raise InputError(f"Date outside published range {days[0]} to {days[-1]}")
    selected = [r for r in rows if (args.date is None or r["date"] == args.date) and
                (args.district is None or r["district"].casefold() == args.district.strip().casefold())]
    if not selected:
        raise InputError("Unknown district. Omit --district to list TFS labels.")
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=updated)
    meta.update(time_zone=ZONE, forecast_dates=days, feed_total=len(rows), returned=len(selected),
                paging_complete=True, warning=NOTICE, districts=11, index_units="unitless",
                attribution=f"© {PUBLISHER}, forecast source BOM. {LICENCE}. {SOURCE}")
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--district", help="exact TFS district name")
    parser.add_argument("--date", help="local YYYY-MM-DD (default all published dates)")
    parser.add_argument("--json", action="store_true")
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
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
        print(f"Issued {meta['latest_data']} | retrieved {meta['retrieved_at']} | {ZONE}")
        print(f"{meta['returned']} of {meta['feed_total']} district days (one feed) | {' '.join(meta['forecast_dates'])}")
        print(NOTICE)
        for row in payload["results"]:
            print(f"{row['date']}  {row['district']}  {row['fire_danger']}  "
                  f"FBI (unitless): {row['fire_behaviour_index']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
