#!/usr/bin/env python3
"""Read the latest hourly station categories from the Air Quality NSW map."""
import html
import re
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.airquality.nsw.gov.au"
URL = "https://" + HOST + "/_design/air-quality-api/connect-data-files/rest-observations"
OWNER = "Climate and Atmospheric Science Branch, DPIE, NSW Government"
LICENCE = "CC BY 4.0 subject to NSW Crown requirements"
AEST = timezone(timedelta(hours=10))
UNITS = {"PM2.5": "µg/m³", "PM2.5d": "µg/m³", "PM10": "µg/m³", "OZONE": "pphm"}
NOTE = "Preliminary station data. Only the determining pollutant is shown. Missing values are unknown."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def field(item, key, required=True):
    value = item[key] if required else item.get(key)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"Unexpected {key}")
    value = (value or "").strip()
    if value.casefold() in ("", "n/a", "null", "undefined"):
        if required:
            raise ValueError(f"Missing {key}")
        return None
    return value


def station(item, now):
    for key in ("AirQualityCategory", "DeterminingPollutant", "DeterminingPollutantValue"):
        if key not in item:
            raise ValueError(f"Missing column {key}")
    hour = int(field(item, "Hour"))
    if not 1 <= hour <= 24:
        raise ValueError("Invalid hour")
    day = datetime.strptime(field(item, "Date"), "%Y-%m-%d")
    end = day.replace(tzinfo=AEST) + timedelta(hours=hour)
    if end > now:
        raise ValueError(f"Future hour ending {end.isoformat()}")
    category = field(item, "AirQualityCategory", False)
    pollutant = field(item, "DeterminingPollutant", False)
    raw = field(item, "DeterminingPollutantValue", False)
    unit = UNITS.get(pollutant)
    value = None
    if raw is not None and unit:
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError("Invalid pollutant reading")
    return dict(station=field(item, "SiteName"), station_id=field(item, "Site_Id"),
                region=field(item, "Region"), station_type=field(item, "SiteType"),
                purpose=field(item, "SitePurpose", False), hour_ending=end.isoformat(),
                category=category, determining_pollutant=pollutant, value=value, unit=unit,
                incomplete=not category or value is None)


def parse(data, now):
    if not isinstance(data, list):
        raise ValueError("Missing station list")
    stations, skipped, markers, regions = {}, [], set(), set()
    positions = {}
    for i, item in enumerate(data, 1):
        label = f"row {i}"
        try:
            if not isinstance(item, dict):
                raise ValueError("Expected map record")
            label += " " + str(item.get("SiteName") or item.get("Site_Id") or "unnamed")
            code, region = field(item, "Site_Id"), field(item, "Region_Id")
            if code == region and field(item, "SiteType", False) is None:
                markers.add(region)
                continue
            regions.add(region)
            if code in positions:
                if code in stations:
                    skipped.append(positions[code] + f" (Duplicate station ID {code})")
                    del stations[code]
                raise ValueError(f"Duplicate station ID {code}, all copies excluded")
            # A malformed first reading still makes the ID ambiguous.
            positions[code] = label
            stations[code] = station(item, now)
        except (KeyError, ValueError, OverflowError) as exc:
            skipped.append(f"{label} ({exc})")
    if not stations:
        raise ValueError("No verifiable station rows. " + (skipped[0] if skipped else "No stations"))
    if not markers:
        raise ValueError("No regional markers at end of map feed, possibly truncated")
    return list(stations.values()), skipped, sorted(regions ^ markers)


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--station", help="Station name fragment or exact station ID")
    group.add_argument("--region", help="Map region name fragment")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = args.region if args.region is not None else args.station
        if term is not None and not plain(term):
            raise Invalid("Supply a nonblank station or region")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=12, max_bytes=500000,
                                            accept="application/json,*/*", expect_json=True)
        if final.partition("#")[0].removesuffix("/") != URL:
            raise ValueError("Redirected away from the station feed")
        data = json.loads(raw.decode("utf-8"))
        meta = provenance(URL, OWNER, licence=LICENCE)
        now = now or datetime.now(AEST)
        rows, skipped, unmatched = parse(data, now)
        key = "region" if args.region else "station"
        if term is not None:
            term = term.strip()
            selected = [r for r in rows if (r["station_id"] == term if args.station and term.isdigit()
                                            else plain(term) in plain(r[key]))]
        else:
            selected = rows
        incomplete = [r["station"] for r in selected if r["incomplete"]]
        meta.update(timezone="AEST (UTC+10)", source_records=len(data), stations=len(rows),
                    returned=len(selected), paging_complete=True, skipped=skipped, skipped_count=len(skipped),
                    unmatched_region_ids=unmatched, incomplete_stations=incomplete,
                    partial=bool(skipped or unmatched or incomplete), note=NOTE)
        old = [r["station"] for r in selected if now - datetime.fromisoformat(r["hour_ending"]) > timedelta(hours=3)]
        if old:
            meta["note"] += " Readings over three hours old at " + ", ".join(old) + "."
        if not selected:
            if skipped or unmatched:
                raise ValueError("No verified match in a partial map feed")
            raise Invalid(f"No matching {key} in the map feed")
        meta["latest_data"] = max(r["hour_ending"] for r in selected)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    reply = lookup(argv)
    m = reply["meta"]
    if "--json" in argv:
        print(json.dumps(reply, ensure_ascii=False, allow_nan=False))
    elif "error" in reply:
        print(reply["error"]["message"], URL, file=sys.stderr)
    else:
        print(f"{m['returned']} of {m['stations']} parsed stations | Hour ending AEST | {m['note']}")
        if m["partial"]:
            print("Partial. Incomplete stations:", ", ".join(m["incomplete_stations"]) or "none")
            for issue in m["skipped"]:
                print("Skipped", issue)
            if m["unmatched_region_ids"]:
                print("Unmatched region IDs", *m["unmatched_region_ids"])
        for r in reply["results"]:
            place = f"{r['station']} ({r['station_id']}, {r['station_type']})"
            value = "unknown" if r["value"] is None else f"{r['value']} {r['unit']}"
            print(r["hour_ending"], r["region"], place, r["purpose"] or "",
                  r["category"] or "unknown", r["determining_pollutant"] or "unknown", value, sep=" | ")
        print(OWNER, LICENCE, URL, "retrieved", m["retrieved_at"])
    return reply.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
