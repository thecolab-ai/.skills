#!/usr/bin/env python3
"""Read City of Adelaide UPark locations and published space reports."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

PUBLISHER = "City of Adelaide"
MAP = "https://www.upark.com.au/upark-adapter/carpark-data.json"
REPORT_HOST = "s3.ap-southeast-2.amazonaws.com"
BASE = f"https://{REPORT_HOST}/dmzweb.adelaidecitycouncil.com/UParkXML/UPark+Space+Availability+by+Carpark+-+"
# Verified UPark entry ID -> shortname, data.sa.gov.au XML filename stem, report label.
REPORTS = {
    "52476": ("rundle", "Rundle+Street", "Rundle Street"),
    "52475": ("gawler", "Gawler+Place", "Gawler Place"),
    "52474": ("topham", "Topham+Mall", "Topham Mall"),
    "52473": ("central-market", "Central+Market", "Central Market"),
    "52472": ("wyatt", "Wyatt+Street", "Wyatt Street"),
    "52471": ("light", "Light+Square", "Light Square"),
    "52470": ("frome", "Frome", "Frome"),
    "52469": ("pirie", "Pirie-Flinders", "Pirie-Flinders"),
    "52468": ("grote", "Grote+Street", "Grote Street"),
    "52467": ("andrew", "Andrew+St", "Andrew"),
}
NOTE = ("Reported spaces, not guaranteed vacancies. Reports give a clock time only. "
        "Date and freshness unknown. Clock check assumes Adelaide local time. "
        "Only parks in the UPark location feed are covered.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_parks(data):
    if not isinstance(data, list) or not data:
        raise ValueError("empty or changed UPark location feed")
    parks = {}
    for item in data:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip()
                                                 for k in ("entry_id", "name", "coords", "url_title")):
            raise ValueError("incomplete UPark location")
        key = item["entry_id"]
        if key in parks or (key in REPORTS and item["url_title"] != REPORTS[key][0]):
            raise ValueError("duplicate or changed UPark identifier")
        lat, lon = map(float, item["coords"].split(","))
        if not (-36 < lat < -34 and 138 < lon < 139):
            raise ValueError("unexpected UPark point outside Adelaide")
        parks[key] = dict(id=key, name=item["name"], longitude=lon, latitude=lat)
    return parks


def read_report(body, expected, local):
    root = ET.fromstring(body)
    rows = root.findall(".//{*}CarparkName")
    if len(rows) != 1 or rows[0].get("Textbox31") != expected:
        raise ValueError(f"missing or mismatched XML report for {expected}")
    raw = rows[0].get("FreeSpaces", "")
    match = re.fullmatch(r"As at:\s*(\d{1,2}):(\d\d):(\d\d) (AM|PM)", root.get("Textbox3", ""))
    if not match or not re.fullmatch(r"[0-9]+", raw):
        raise ValueError(f"invalid space count or report time for {expected}")
    hour, minute, second = map(int, match.groups()[:3])
    if not (1 <= hour <= 12 and minute < 60 and second < 60):
        raise ValueError("invalid UPark clock")
    hour = hour % 12 + (12 if match[4] == "PM" else 0)
    # A clock comparison can reject an old reading, never establish its date.
    lag = ((local.hour-hour)*3600 + (local.minute-minute)*60 + local.second-second) % 86400
    return dict(reported_at=match[0], free_spaces=int(raw) if lag <= 900 else None,
                count_state="reported" if lag <= 900 else "clock outside 15-minute window")


def lookup(args, meta):
    if args.name is not None and not args.name.strip():
        raise InputError("name must not be blank")
    data = nzfetch.fetch_json(MAP, timeout=10, allowed_hosts={"www.upark.com.au"}, max_bytes=100000)
    meta.update(provenance(MAP, PUBLISHER))
    parks = parse_parks(data)
    if REPORTS.keys() - parks.keys():
        raise ValueError("location feed missing a known reporting park")
    zone = ZoneInfo("Australia/Adelaide")
    results = []
    for key, park in parks.items():
        if args.name and args.name.strip().casefold() not in park["name"].casefold():
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= park["longitude"] <= east and south <= park["latitude"] <= north):
                continue
        if key in REPORTS:
            _, stem, expected = REPORTS[key]
            url = BASE + stem + ".xml"
            body, _, final = nzfetch.fetch_bytes(url, timeout=8, max_bytes=50000, allowed_hosts={REPORT_HOST})
            if final != url:
                raise ValueError("unexpected UPark report redirect")
            stamp = datetime.now(timezone.utc)
            park.update(read_report(body, expected, stamp.astimezone(zone)))
            park.update(provenance(url, PUBLISHER, licence="CC BY 4.0", retrieved_at=stamp.isoformat()))
        else:
            park.update(free_spaces=None, reported_at=None, count_state="no verified report")
            park.update(provenance(MAP, PUBLISHER, retrieved_at=meta["retrieved_at"]))
        results.append(park)
    if not results:
        raise InputError("no matching car park in the UPark feed. Availability unknown")
    unknown = sum(r["free_spaces"] is None for r in results)
    meta.update(feed_count=len(parks), matched=len(results), unknown_counts=unknown, partial=bool(unknown),
                paging_complete=True, timezone="Australia/Adelaide", note=NOTE)
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in results], meta)
    return result_envelope(results, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="substring of the published park name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(MAP, PUBLISHER)
    try:
        args = parser.parse_args(argv)
        data = lookup(args, meta)
    except InputError as exc:
        data = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Australia/Adelaide timezone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        data = error_envelope(6, f"invalid UPark response: {exc}", meta)
    if "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{PUBLISHER} · {MAP} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['feed_count']} parks. {NOTE}")
        for row in data["results"]:
            count = row["free_spaces"]
            text = f"{count} spaces" if count is not None else f"unknown ({row['count_state']})"
            print(f"{row['name']} · {text} · {row['reported_at'] or 'time unknown'}")
            print(f"  {row['source_url']} · retrieved {row['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
