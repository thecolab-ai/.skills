#!/usr/bin/env python3
"""Read the latest reported Canberra air monitoring hour."""
import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

STATIONS = ("Civic", "Florey", "Monash")
AEST = timezone(timedelta(hours=10))
FIELDS = {
    "pm2_5_1_hr": "pm2_5_1h_ug_m3",
    "pm10_1_hr": "pm10_1h_ug_m3",
    "o3_1hr": "ozone_1h_ppm",
    "no2": "no2_1h_ppm",
    "co": "co_8h_ppm",
    "aqi_site": "site_aqi",
}
URL = ("https://www.data.act.gov.au/resource/94a5-zqnn.json"
       "?%24select=name,datetime,no2,o3_1hr,co,pm10_1_hr,pm2_5_1_hr,aqi_site"
       "&%24order=datetime%20DESC,name&%24limit=4")
NOTICE = "Unverified ACT Government measurements. Timestamps interpreted as AEST (UTC+10)."


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def reading(row, key):
    raw = row.get(key)
    if raw is None:
        return None
    if not isinstance(raw, str) or not math.isfinite(float(raw)):
        raise ValueError(f"Bad measurement for {key}")
    return float(raw)


def parse_hour(data, now):
    # The first older record proves the latest hour fits in one response.
    if not isinstance(data, list) or len(data) != len(STATIONS) + 1:
        raise ValueError("Expected three stations and one earlier record")
    times = []
    for row in data:
        if not isinstance(row, dict) or row.get("name") not in STATIONS:
            raise ValueError("Unknown air monitoring station")
        if not isinstance(row.get("datetime"), str):
            raise ValueError("Missing observation time")
        times.append(datetime.strptime(row["datetime"], "%Y-%m-%dT%H:00:00.000").replace(tzinfo=AEST))
    stamp = times[0]
    if times[:3] != [stamp] * 3 or times[3] >= stamp or sorted(r["name"] for r in data[:3]) != list(STATIONS):
        raise ValueError("Latest hour is incomplete, duplicated or has extra stations")
    if stamp > now or now - stamp > timedelta(hours=3):
        raise ValueError(f"Stale or future reporting hour {stamp.isoformat()}")
    rows = []
    for row in data[:3]:
        values = {name: reading(row, key) for key, name in FIELDS.items()}
        missing = [k for k, v in values.items() if v is None]
        if len(missing) == len(values):
            raise ValueError(f"No measurements for {row['name']}")
        rows.append(dict(station=row["name"], observed_at=stamp.isoformat(), missing=missing, **values))
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", type=str.title, choices=STATIONS, help="default all three stations")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "ACT Government", licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        data = nzfetch.fetch_json(URL, timeout=10, allowed_hosts={"www.data.act.gov.au"}, max_bytes=32000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = parse_hour(data, now)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, nzfetch.UnexpectedReply) as exc:
        return error_envelope(6, f"Invalid ACT air monitoring data: {exc}", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    if args.station:
        rows = [r for r in rows if r["station"] == args.station]
    meta.update(latest_data=rows[0]["observed_at"], hour_stations=len(STATIONS), returned=len(rows),
                paging_complete=True, partial=any(r["missing"] for r in rows), notice=NOTICE)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"{NOTICE} CC BY 4.0\n{URL}\nRetrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['hour_stations']} stations for {meta['latest_data']}")
        print("Station | PM2.5 | PM10 (1h µg/m³) | O3 | NO2 (1h ppm) | CO (8h ppm) | Site AQI")
        for r in result["results"]:
            print(r["station"], *(r[k] if r[k] is not None else "unknown" for k in FIELDS.values()), sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
