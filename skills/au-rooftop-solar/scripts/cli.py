#!/usr/bin/env python3
"""Read estimated NEM rooftop solar output in MW from NEMWeb."""
import argparse
import csv
import io
import json
import math
import re
import sys
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

INDEX = "https://nemweb.com.au/Reports/Current/ROOFTOP_PV/ACTUAL/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
REGIONS = ("NSW1", "QLD1", "SA1", "TAS1", "VIC1")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=10, allowed_hosts={"nemweb.com.au"}, max_bytes=1_000_000)
REPORT = re.compile(r"/Reports/CURRENT/ROOFTOP_PV/ACTUAL/PUBLIC_ROOFTOP_PV_ACTUAL_"
                    r"(MEASUREMENT|SATELLITE)_(\d{14})_(\d{16})\.zip", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def interval(value):
    try:
        end = datetime.strptime(value, "%Y-%m-%dT%H:%M").replace(tzinfo=AEST)
        if end.minute in (0, 30) and end.strftime("%Y-%m-%dT%H:%M") == value:
            return end
    except ValueError:
        pass
    raise InputError("Expected an AEST interval end YYYY-MM-DDTHH:00 or YYYY-MM-DDTHH:30")


def select_report(html, requested):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete solar directory")
    reports = []
    for path in re.findall(r'<a\s+href="([^"]+)"', html, re.I):
        if path.upper() == "/REPORTS/CURRENT/ROOFTOP_PV":
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in rooftop PV directory")
        method, stamp, serial = match.groups()
        if method.upper() != "MEASUREMENT":
            continue
        published = datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=AEST)
        if published.minute % 30 or published.second:
            raise ValueError("Unexpected measurement report time")
        reports.append((published - timedelta(minutes=30), serial, path))
    if not reports:
        raise ValueError("No AEMO rooftop PV measurement files listed")
    matches = [r for r in reports if not requested or r[0] == requested]
    if not matches:
        raise InputError(f"Interval unavailable. Listing covers {min(reports)[0]} to {max(reports)[0]}")
    end, serial, path = max(matches)
    return "https://nemweb.com.au" + path, end, serial


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".csv"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 50_000:
            raise ValueError("Expected one matching rooftop CSV up to 50 kB")
        return archive.read(files[0]).decode("utf-8-sig")


def parse(text, end, serial):
    rows = list(csv.reader(io.StringIO(text), strict=True))
    if (len(rows) != 8 or rows[0][:5] != ["C", "NEMP.WORLD", "ROOFTOP_PV_ACTUAL_MEASUREMENT", "AEMO", "PUBLIC"]
            or rows[0][7:8] != [serial] or rows[-1] != ["C", "END OF REPORT", "8"]):
        raise ValueError("Wrong or incomplete AEMO rooftop report")
    header = rows[1]
    if header[:4] != ["I", "ROOFTOP", "ACTUAL", "2"] or len(set(header[4:])) != len(header[4:]):
        raise ValueError("Unexpected rooftop report header")
    results = {}
    for row in rows[2:-1]:
        if row[:4] != ["D", "ROOFTOP", "ACTUAL", "2"]:
            raise ValueError("Unexpected rooftop row")
        record = dict(zip(header[4:], row[4:], strict=True))
        if (record["TYPE"] != "MEASUREMENT" or
                record["INTERVAL_DATETIME"] != end.strftime("%Y/%m/%d %H:%M:%S")):
            raise ValueError("Unexpected method or interval in rooftop report")
        region = record["REGIONID"]
        mw, qi = float(record["POWER"]), float(record["QI"])
        if not math.isfinite(mw) or mw < 0 or not math.isfinite(qi):
            raise ValueError("Invalid MW or QI value")
        results[region] = dict(region=region, estimated_rooftop_mw=mw, qi=qi)
    if set(results) != set(REGIONS):
        raise ValueError("Expected all five NEM regions")
    return [results[region] for region in REGIONS]


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=str.upper, choices=REGIONS, help="NEM region ID (default all)")
    parser.add_argument("--end", type=interval, help="interval ending YYYY-MM-DDTHH:MM AEST (default latest)")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-rooftop-solar: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, end, serial = select_report(nzfetch.fetch_text(INDEX, **FETCH), args.end)
        body, _, final = nzfetch.fetch_bytes(url, **FETCH)
        if final != url:
            raise ValueError("Unexpected rooftop PV report redirect")
        records = parse(unpack(body, url), end, serial)
        if end > now() or (not args.end and now() - end > timedelta(minutes=70)):
            return fail(5, f"Stale or future rooftop PV interval ending {end.isoformat()}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}")
    except (ValueError, KeyError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=end.isoformat())
    selected = [r for r in records if args.region is None or r["region"] == args.region]
    meta.update(method="MEASUREMENT", total_regions=len(records), returned=len(selected), complete=True)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"AEMO estimated rooftop solar ending {end.isoformat()} (AEST), {len(selected)}/5 regions, report complete")
        for r in selected:
            print(f"{r['region']}  {r['estimated_rooftop_mw']} MW  QI {r['qi']}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
