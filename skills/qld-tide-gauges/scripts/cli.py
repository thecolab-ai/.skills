#!/usr/bin/env python3
"""Read the latest tide gauge reports from Queensland's Coastal Data System."""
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

URL = "https://apps.des.qld.gov.au/data-sets/storm-tides/stdtide-7dayopdata.csv"
AEST = timezone(timedelta(hours=10))
HEADERS = ["Site", "Seconds", "DateTime", "Water Level", "Prediction", "Residual", "Latitude", "Longitude"]
NOTICE = ("Preliminary data. Heights interpreted as metres. Datum unspecified in CSV. "
          "Coverage limited to this file. Unsuitable for navigation.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def level(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("Non-finite tide measurement")
    return None if value == -99 else value


def parse_feed(text, now):
    reader = csv.reader(io.StringIO(text), skipinitialspace=True, strict=True)
    label = next(reader, [])
    if not text.endswith("\n") or len(label) != 1 or next(reader, []) != HEADERS:
        raise ValueError("Truncated file or changed tide CSV header")
    issued = datetime.strptime(label[0], "Tide Data provided @ %H:%Mhrs on %d-%m-%Y").replace(tzinfo=AEST)
    if issued > now or now - issued > timedelta(hours=2):
        raise ValueError(f"Stale or future tide file issued {issued.isoformat()}")
    latest, measured, counts = {}, {}, {}
    first = None
    for row in reader:
        if len(row) != len(HEADERS) or not row[0].strip() or not row[1].isdigit():
            raise ValueError(f"Invalid record on line {reader.line_num}")
        site = row[0].strip()
        time = datetime.fromtimestamp(int(row[1]), AEST)
        if time.strftime("%Y-%m-%dT%H:%M") != row[2] or time.second or time > issued:
            raise ValueError(f"Inconsistent date at {site}")
        if site in latest:
            if time - latest[site][0] != timedelta(minutes=10):
                raise ValueError(f"Duplicate or missing ten-minute interval at {site}")
        elif first is None:
            first = time
        elif time != first:
            raise ValueError(f"Incomplete time range at {site}")
        water, prediction, residual = map(level, row[3:6])
        record = dict(time=time.isoformat(timespec="minutes"), water_level_m=water,
                      prediction_m=prediction, residual_m=residual)
        latest[site] = (time, record)
        counts[site] = counts.get(site, 0) + 1
        if water is not None:
            measured[site] = (time, record)

    if not latest or len(set(counts.values())) != 1:
        raise ValueError("Empty file or inconsistent site coverage")
    results = []
    for site, (time, interval) in latest.items():
        if issued - time > timedelta(minutes=15):
            raise ValueError(f"Incomplete recent intervals at {site}")
        last, obs = measured.get(site, (None, None))
        results.append(dict(site=site, latest_interval=interval, last_measurement=obs,
                            measurement_stale=now - last > timedelta(hours=2) if last else None))
    return issued, first, results


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    latest = sub.add_parser("latest", help="latest report per site", allow_abbrev=False)
    latest.add_argument("--site", help="exact site identifier (default all sites in file)")
    latest.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "Queensland Government", licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        text = nzfetch.fetch_text(URL, allowed_hosts={"apps.des.qld.gov.au"}, timeout=20,
                                  max_bytes=5_000_000, encoding="utf-8-sig")
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        issued, first, rows = parse_feed(text, now)
        total = len(rows)
        if args.site is not None:
            query = args.site.strip().casefold()
            rows = [r for r in rows if query == r["site"].casefold()]
            if len(rows) != 1:
                raise InvalidInput("Unknown or ambiguous site. Run latest without --site for the published names.")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error, OverflowError, OSError) as exc:
        return error_envelope(6, f"Invalid Queensland tide data: {exc}", meta)
    meta.update(latest_data=rows[0]["latest_interval"]["time"], issued_at=issued.isoformat(timespec="minutes"),
                file_start=first.isoformat(timespec="minutes"), file_sites=total, returned=len(rows),
                paging_complete=True, notice=NOTICE)
    return result_envelope(rows, meta)


def display(record):
    values = [record[k] for k in ("water_level_m", "prediction_m", "residual_m")]
    return record["time"] + "  " + " / ".join("unknown" if x is None else f"{x:.3f}" for x in values)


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
        print("Water level / prediction / residual (m)")
        for row in data["results"]:
            print(row["site"], display(row["latest_interval"]))
            if not row["last_measurement"]:
                print("  No measured level in file")
            elif row["last_measurement"] != row["latest_interval"]:
                flag = " STALE" if row["measurement_stale"] else ""
                print("  Last measured", display(row["last_measurement"]) + flag)
            elif row["measurement_stale"]:
                print("  STALE measurement")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
