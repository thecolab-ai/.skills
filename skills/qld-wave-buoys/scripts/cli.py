#!/usr/bin/env python3
"""Read the latest observations from Queensland's Coastal Data System."""
import argparse
import csv
import io
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://apps.des.qld.gov.au/data-sets/waves/wave-7dayopdata.csv"
AEST = timezone(timedelta(hours=10))
HEADERS = ("Site,SiteNumber,Seconds,DateTime,Latitude,Longitude,Hs,Hmax,Tp,Tz,"
           "SST,Direction,Current Speed,Current Direction").split(",")
FIELDS = ("significant_height_m", "max_height_m", "peak_period_s",
          "zero_crossing_period_s", "sea_surface_temperature_c", "peak_from_deg_true")
NOTICE = "Preliminary buoy observations. Values may be anomalous. Coverage limited to sites in this file."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def measurement(name, raw):
    if not raw:
        return None
    value = float(raw)
    if value == -99.9:
        return None
    if not math.isfinite(value) or value < 0 or (name == FIELDS[-1] and value > 360):
        raise ValueError(f"Invalid {name}")
    return value


def parse_feed(text, now):
    if not text.endswith("\n"):
        raise ValueError("Incomplete last line")
    reader = csv.reader(io.StringIO(text), skipinitialspace=True, strict=True)
    label = next(reader, [])
    if len(label) != 1 or next(reader, []) != HEADERS:
        raise ValueError("Missing or changed CSV header")
    issued = datetime.strptime(label[0], "Wave Data provided @ %H:%Mhrs on %d-%m-%Y").replace(tzinfo=AEST)
    if issued > now or now - issued > timedelta(hours=3):
        raise ValueError(f"Stale or future file issued {issued.isoformat()}")
    newest = {}
    seen = set()
    for row in reader:
        if len(row) != len(HEADERS):
            raise ValueError(f"Wrong column count on line {reader.line_num}")
        site, number, seconds, time = [s.strip() for s in row[:4]]
        if not site or not number or not seconds.isdigit() or len(time) != 19 or time[10] not in " T":
            raise ValueError(f"Invalid site or timestamp on line {reader.line_num}")
        stamp = datetime.fromisoformat(time).replace(tzinfo=AEST)
        # One-minute discrepancies occur between the two clock fields.
        if abs(stamp.timestamp() - int(seconds)) > 60 or stamp > issued + timedelta(seconds=59):
            raise ValueError(f"Inconsistent date at {site}")
        if (number, stamp) in seen or (number in newest and newest[number][1] != site):
            raise ValueError(f"Conflicting site or duplicate observation at {site}")
        seen.add((number, stamp))
        if number not in newest or stamp > newest[number][0]:
            newest[number] = (stamp, site, row[6:12])
    if not newest:
        raise ValueError("No buoy records")
    results = []
    for number, (stamp, site, values) in newest.items():
        fields = {k: measurement(k, v) for k, v in zip(FIELDS, values)}
        results.append(dict(site=site, site_number=number, observed_at=stamp.isoformat(),
                            stale=now - stamp > timedelta(hours=3),
                            missing=[k for k, v in fields.items() if v is None], **fields))
    return issued, results


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    latest = sub.add_parser("latest", help="latest report per site", allow_abbrev=False)
    latest.add_argument("--site", help="exact site name or number (default all sites in file)")
    latest.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "Queensland Government", licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        text = nzfetch.fetch_text(URL, allowed_hosts={"apps.des.qld.gov.au"}, timeout=10,
                                  max_bytes=4_000_000, encoding="utf-8-sig")
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        issued, rows = parse_feed(text, now)
        total = len(rows)
        if args.site is not None:
            query = args.site.strip().casefold()
            rows = [r for r in rows if query in (r["site"].casefold(), r["site_number"].casefold())]
            if len(rows) != 1:
                raise InvalidInput("Unknown or ambiguous site. Run latest without --site for the published names.")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error, OverflowError) as exc:
        return error_envelope(6, f"Invalid Queensland wave data: {exc}", meta)
    meta.update(latest_data=max(r["observed_at"] for r in rows),
                issued_at=issued.isoformat(timespec="minutes"), file_sites=total,
                returned=len(rows), paging_complete=True, notice=NOTICE)
    return result_envelope(rows, meta)


def main(argv):
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"Queensland Government (CC BY 4.0) • {URL}\n{NOTICE}")
        print(f"Issued {meta['issued_at']} • retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['file_sites']} sites in one file • AEST")
        print("Site (ID) | observed | significant m | max m | peak s | zero crossing s | SST °C | from ° true")
        for r in data["results"]:
            values = " | ".join(str(r[k]) if r[k] is not None else "unknown" for k in FIELDS)
            flag = " STALE" if r["stale"] else ""
            print(f"{r['site']} ({r['site_number']}) | {r['observed_at']}{flag} | {values}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
