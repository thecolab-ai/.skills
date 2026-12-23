#!/usr/bin/env python3
"""Read fire danger and ban forecasts from the SA Country Fire Service."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://data.eso.sa.gov.au/prod/cfs/criimson/fireDangerRating.xml"
PUBLISHER = "SA Country Fire Service"
TITLE = "SA Country Fire Service Fire Danger and Total Fire Ban Information"
LICENCE = "CC BY 4.0 for covered CFS content"
ZONE = "Australia/Adelaide"
NOTICE = ("Forecasts and declarations can change. A false flag only describes this snapshot. "
          "Other restrictions may apply. Ratings may differ from index thresholds.")
RATINGS = {"No Rating", "Moderate", "High", "Extreme", "Catastrophic"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(node, path):
    children = node.findall(path)
    if len(children) != 1 or len(children[0]) or not (children[0].text or "").strip():
        raise ValueError(f"Missing or malformed {path}")
    return children[0].text.strip()


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return stamp


def parse_period(period, zone):
    start = timestamp(period.get("start-time-local", ""))
    end = timestamp(period.get("end-time-local", ""))
    for label, stamp in (("start", start), ("end", end)):
        utc = timestamp(period.get(f"{label}-time-utc", ""))
        if (stamp != utc or utc.utcoffset() != timedelta(0) or stamp.time() != time.min
                or stamp.utcoffset() != stamp.astimezone(zone).utcoffset()):
            raise ValueError("Inconsistent local and UTC forecast times")
    if end.date() != start.date() + timedelta(days=1):
        raise ValueError("Expected one local day per forecast")
    rating = field(period, "text[@type='fire_danger']")
    ban = field(period, "text[@type='fire_ban']")
    index = field(period, "text[@type='fbi']")
    if rating not in RATINGS or ban not in {"true", "false"} or not index.isdecimal():
        raise ValueError("Unknown fire danger, ban or index value")
    return dict(date=start.date().isoformat(), start=start.isoformat(), end=end.isoformat(),
                fire_danger=rating, total_fire_ban=ban == "true", fire_behaviour_index=int(index))


def parse_feed(xml, now):
    root = ET.fromstring(xml)
    if (root.tag != "product" or field(root, "Title") != TITLE or "\ufffd" in xml
            or field(root, "header/feedAvailable") != "true" or field(root, "header/forecastActive") != "true"
            or len(root.findall("forecast")) != 1 or any(n.get("rel") == "next" for n in root.iter())):
        raise ValueError("CFS forecast unavailable, inactive or changed")
    zone = ZoneInfo(ZONE)
    updated = field(root, "updated")
    if not timedelta(minutes=-5) <= now - timestamp(updated) <= timedelta(hours=25):
        raise ValueError(f"Stale or future CFS update {updated}")
    today = now.astimezone(zone).date()
    areas = root.findall("forecast/area[@type='fire-district']")
    if (len(areas) != 15 or {a.get("districtID") for a in areas} != {str(i) for i in range(1, 16)}
            or len({a.get("description", "").strip().casefold() for a in areas}) != 15):
        raise ValueError("Expected 15 distinct CFS districts")
    rows = []
    horizon = None
    for area in areas:
        name = area.get("description", "").strip()
        periods = area.findall("forecast-period")
        if horizon is None:
            horizon = len(periods)
        if not name or len(periods) != horizon or not 4 <= horizon <= 5:
            raise ValueError("Incomplete district or inconsistent forecast horizon")
        for i, period in enumerate(periods):
            row = parse_period(period, zone)
            if period.get("index") != str(i + 1) or row["date"] != (today + timedelta(days=i)).isoformat():
                raise ValueError("Missing, stale or out-of-sequence forecast period")
            rows.append(dict(district=name, district_id=area.get("districtID"), **row))
    return updated, rows


def lookup(args):
    if args.date is not None:
        try:
            if date.fromisoformat(args.date).isoformat() != args.date:
                raise ValueError
        except ValueError:
            raise InputError("Expected local date YYYY-MM-DD")
    xml = nzfetch.fetch_text(SOURCE, timeout=10, allowed_hosts={"data.eso.sa.gov.au"})
    now = datetime.now(timezone.utc)
    updated, rows = parse_feed(xml, now)
    days = sorted({row["date"] for row in rows})
    when = args.date if args.date is not None else days[0]
    if when not in days:
        raise InputError(f"Date outside published range {days[0]} to {days[-1]}")
    selected = [r for r in rows if r["date"] == when and
                (args.district is None or r["district"].casefold() == args.district.strip().casefold())]
    if not selected:
        raise InputError("Unknown fire ban district. Omit --district to list CFS labels.")
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=updated)
    meta.update(time_zone=ZONE, forecast_dates=days, feed_total=len(rows), returned=len(selected),
                paging_complete=True, warning=NOTICE, districts=15, index_units="unitless",
                attribution=f"The Government of South Australia, {TITLE}, sourced on {now.date()}, {SOURCE}")
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--district", help="exact CFS district name")
    parser.add_argument("--date", help="local YYYY-MM-DD (default today)")
    parser.add_argument("--json", action="store_true")
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ET.ParseError, ValueError, ZoneInfoNotFoundError, OverflowError) as exc:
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
        print(f"Updated {meta['latest_data']} | retrieved {meta['retrieved_at']} | {ZONE}")
        print(f"{meta['returned']} of {meta['feed_total']} district days (one feed) | {' '.join(meta['forecast_dates'])}")
        print(NOTICE)
        for row in payload["results"]:
            print(f"{row['date']}  {row['district']}  {row['fire_danger']}  "
                  f"Total fire ban: {row['total_fire_ban']}  FBI (unitless): {row['fire_behaviour_index']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
