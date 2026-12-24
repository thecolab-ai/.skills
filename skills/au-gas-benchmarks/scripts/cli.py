#!/usr/bin/env python3
"""Read firm daily Gas Supply Hub benchmarks from NEMWeb."""
import argparse
import csv
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

INDEX = "https://nemweb.com.au/Reports/Current/GSH/Benchmark_Price/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
LOCATIONS = ("CUL", "MOOMBA", "SEQ", "WAL", "WIL")
WINDOW = 30
WARNING = ("Firm day-ahead benchmarks. A published price does not establish that gas traded. "
           "Prices are in AUD per GJ.")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=10, allowed_hosts={"nemweb.com.au"}, max_bytes=1_000_000)
REPORT = re.compile(r"/Reports/CURRENT/GSH/Benchmark_Price/PUBLIC_WALLUMBILLABENCHMARKPRICE_(\d{8})_(\d{16})\.zip", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def latest(html):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete benchmark directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    reports = []
    for path in links:
        if path.upper() == "/REPORTS/CURRENT/GSH" or re.fullmatch(
                r"/Reports/CURRENT/GSH/Benchmark_Price/PUBLIC_WALLUMBILLABENCHMARKPRICE_\d{8}\.zip", path, re.I):
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in benchmark directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO benchmark reports listed")
    stamp, serial, path = max(reports)
    return "https://nemweb.com.au" + path, datetime.strptime(stamp, "%Y%m%d").date(), serial


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 4_000_000:
            raise ValueError("Expected one matching benchmark CSV up to 4 MB")
        return archive.read(files[0]).decode("utf-8-sig")


HEADER = ("I,GSH,BENCHMARK_PRICE,1,GAS_DATE,PRODUCT_LOCATION,PRODUCT_TYPE,BENCHMARK_PRICE,"
          "IS_FIRM,LASTCHANGED").split(",")


def parse(text, stamp, serial, clock):
    rows = list(csv.reader(io.StringIO(text), strict=True))
    if (len(rows) < 3 or rows[0][:5] != ["C", "NEMP.WORLD", "GSH_BENCHMARK_PRICE_FIRM", "AEMO", "PUBLIC"]
            or rows[0][7:8] != [serial] or rows[1] != HEADER or rows[-1] != ["C", "END OF REPORT", str(len(rows))]):
        raise ValueError("Wrong or incomplete GSH report")
    issued = datetime.strptime(" ".join(rows[0][5:7]), "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
    if issued.date() != stamp or not timedelta(0) <= clock - issued <= timedelta(hours=26):
        raise ValueError("Stale, future or mismatched benchmark timestamp")
    last = stamp + timedelta(days=1)
    first = last - timedelta(days=WINDOW - 1)
    data = {}
    for row in rows[2:-1]:
        if row[:4] != ["D", "GSH", "BENCHMARK_PRICE", "1"]:
            raise ValueError("Unexpected benchmark table")
        raw, code, product, amount, firm, change = row[4:]
        day = datetime.strptime(raw, "%Y/%m/%d 00:00:00").date()
        if day < first:
            continue
        if (day > last or code not in LOCATIONS or (day, code) in data
                or product != "Gas - NG DA Days" or firm != "1"):
            raise ValueError("Unexpected day, location, product, duplicate or non-firm benchmark")
        updated = datetime.strptime(change, "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
        if updated > issued or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", amount):
            raise ValueError("Invalid benchmark price or last update")
        data[day, code] = dict(gas_day=day.isoformat(), location=code, product=product,
                               benchmark_aud_per_gj=amount, firm=True, last_changed=updated.isoformat())
    if len(data) != WINDOW * len(LOCATIONS):
        raise ValueError("Missing daily benchmark price or location")
    return data, first, last, issued


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", type=str.upper, choices=LOCATIONS, help="default all five")
    parser.add_argument("--day", help="gas day YYYY-MM-DD, default latest benchmark day")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-benchmarks: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, stamp, serial = latest(nzfetch.fetch_text(INDEX, **FETCH))
        body, _, final = nzfetch.fetch_bytes(url, **FETCH)
        if final != url:
            raise ValueError("Unexpected report redirect")
        records, first, last, issued = parse(unpack(body, url), stamp, serial, now())
        day = last.isoformat() if args.day is None else args.day
        selected = [r for (d, code), r in records.items()
                    if d.isoformat() == day and (not args.location or code == args.location)]
        if not selected:
            raise InputError(f"Choose a gas day from {first} to {last}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=last.isoformat())
    meta.update(issued_at=issued.isoformat(), first_day=first.isoformat(), total=len(records),
                returned=len(selected), complete=True, warning=WARNING)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"AEMO GSH issued {issued.isoformat()} AEST | gas day {day} | "
              f"{len(selected)} of {len(records)} benchmarks in complete {first} to {last} window")
        print(WARNING)
        for r in selected:
            print(f"{r['location']} | {r['benchmark_aud_per_gj']} AUD/GJ | updated {r['last_changed']}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
