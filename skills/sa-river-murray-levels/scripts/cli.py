#!/usr/bin/env python3
"""Read daily South Australian River Murray and Lower Lakes elevations from WaterConnect."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

API = "https://apps.waterconnect.sa.gov.au/River.Murray.Water.Level.API/data"
PAGE = "https://www.waterconnect.sa.gov.au/River-Murray/SitePages/Daily.aspx"
PUBLISHER = "Government of South Australia (WaterConnect)"
CREDIT = "© Crown in right of the State of South Australia. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
# In river order. The daily page and its JSON do not list exactly the same stations.
STATIONS = (
    "Lock 6 us", "Lock 6 ds", "Renmark Pump Stn", "Lock 5 us", "Lock 5 ds", "Lyrup",
    "Berri", "Lock 4 us", "Lock 4 ds", "Loxton", "Cobdogla", "Lock 3 us", "Lock 3 ds",
    "Overland Corner", "Waikerie", "Lock 2 us", "Lock 2 ds", "Cadell", "Morgan",
    "Lock 1 us", "Lock 1 ds", "Swan Reach", "Mannum PS", "Murray Bridge", "Wellington",
    "Lake Alexandrina", "Milang", "Goolwa", "Meningie", "Clayton Bay",
)
PAGE_ONLY = {"Cobdogla", "Waikerie", "Cadell"}
NOTE = ("Daily elevation in metres above Australian Height Datum. Depth, flow, exact reading time "
        "and live conditions are unknown. Missing values are not zero.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate WaterConnect fields")
    return record


def parse(text, local_now):
    record = json.loads(text, object_pairs_hook=unique)
    if not isinstance(record, dict) or not isinstance(record.get("Date"), str):
        raise ValueError("Missing daily level report or date")
    day = datetime.strptime(record.pop("Date"), "%d/%m/%Y").date()
    if not local_now.date() - timedelta(days=1) <= day <= local_now.date():
        raise ValueError(f"Stale or future WaterConnect report dated {day}. Daily levels unknown")
    if set(record) - set(STATIONS) or set(STATIONS) - set(record) - PAGE_ONLY:
        raise ValueError("Incomplete report or changed WaterConnect stations")
    rows = []
    for key in STATIONS:
        label = key.replace(" us", " upstream").replace(" ds", " downstream").replace(" Stn", " Station")
        raw = record.get(key)
        if key not in record:
            state = "absent from feed"
        elif raw == "":
            state = "blank in feed"
        elif isinstance(raw, str) and re.fullmatch(r"-?\d{1,3}(?:\.\d+)?", raw):
            state = "reported"
        else:
            raise ValueError(f"Unexpected water level format at {label}")
        rows.append(dict(station=label, source_field=key, reading=state,
                         level_m_ahd=float(raw) if state == "reported" else None))
    if not any(r["reading"] == "reported" for r in rows):
        raise ValueError("No reported levels in WaterConnect response")
    return day, rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", help="part of a station name, e.g. Lock 6")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.station.strip().casefold() if args.station is not None else ""
        if args.station is not None and not term:
            raise InputError("Supply a non-empty station name")
        text = nzfetch.fetch_text(API, allowed_hosts={"apps.waterconnect.sa.gov.au"}, timeout=15, max_bytes=20000)
        now = datetime.now(ZoneInfo("Australia/Adelaide"))
        day, rows = parse(text, now)
        found = [r for r in rows if term in r["station"].casefold() or term in r["source_field"].casefold()]
        if not found:
            raise InputError("Unknown station. Omit --station to list all names.")
        meta = provenance(API, PUBLISHER, licence=CREDIT, latest_data=day.isoformat(), retrieved_at=now.isoformat())
        meta.update(source_page=PAGE, total_stations=len(rows), returned=len(found), paging_complete=True,
                    reported_in_results=sum(r["reading"] == "reported" for r in found),
                    report_day="today" if day == now.date() else "previous day",
                    time_zone="Australia/Adelaide", note=NOTE)
        data = result_envelope(found, meta)
    except (InputError, nzfetch.FetchError, ValueError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"WaterConnect network error: {exc}"
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Adelaide time zone data required"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(API, PUBLISHER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{PUBLISHER} · {API} · {CREDIT}")
        print(f"{day} ({meta['report_day']} in Adelaide) · retrieved {meta['retrieved_at']}")
        print(f"{len(found)} of {len(rows)} stations · {meta['reported_in_results']} readings · {NOTE}")
        for r in found:
            value = f"{r['level_m_ahd']} m AHD" if r["reading"] == "reported" else f"unknown ({r['reading']})"
            print(f"{r['station']} · {value}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
