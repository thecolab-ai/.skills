#!/usr/bin/env python3
"""Read one AEMO NEM dispatch interval from NEMWeb."""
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

INDEX = "https://nemweb.com.au/Reports/Current/DispatchIS_Reports/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
REGIONS = ("NSW1", "QLD1", "SA1", "TAS1", "VIC1")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=10, allowed_hosts={"nemweb.com.au"}, max_bytes=1_000_000)
REPORT = re.compile(r"/Reports/CURRENT/DispatchIS_Reports/PUBLIC_DISPATCHIS_(\d{12})_(\d{16})\.zip", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def latest(html):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete dispatch directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    reports = []
    for path in links:
        if path.upper() in ("/REPORTS/CURRENT", "/REPORTS/CURRENT/DISPATCHIS_REPORTS/DUPLICATE"):
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in dispatch directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO dispatch reports listed")
    stamp, serial, path = max(reports)
    end = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=AEST)
    if end.minute % 5:
        raise ValueError("Invalid dispatch interval")
    return "https://nemweb.com.au" + path, end, serial


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 4_000_000:
            raise ValueError("Expected one matching dispatch CSV up to 4 MB")
        return archive.read(files[0]).decode("utf-8-sig")


def parse(text, end, serial):
    rows = list(csv.reader(io.StringIO(text), strict=True))
    if (not rows or rows[0][:5] != ["C", "NEMP.WORLD", "DISPATCHIS", "AEMO", "PUBLIC"]
            or rows[0][7:8] != [serial] or rows[-1] != ["C", "END OF REPORT", str(len(rows))]):
        raise ValueError("Wrong or incomplete AEMO dispatch report")
    tables = {"PRICE": {}, "REGIONSUM": {}}
    headers = {}
    for row in rows[1:-1]:
        if len(row) < 4 or row[0] not in ("D", "I"):
            raise ValueError("Malformed dispatch report row")
        kind, group, table, version = row[:4]
        if group != "DISPATCH" or table not in tables:
            continue
        if kind == "I":
            if table in headers or len(set(row[4:])) != len(row[4:]):
                raise ValueError(f"Duplicate {table} header")
            headers[table] = (version, row[4:])
            continue
        if table not in headers or version != headers[table][0]:
            raise ValueError(f"Missing or mismatched {table} header")
        record = dict(zip(headers[table][1], row[4:], strict=True))
        region = record["REGIONID"]
        if region in tables[table] or record["INTERVENTION"] != "0" or record["RUNNO"] != "1":
            raise ValueError("Multiple runs or an intervention. Cannot identify a single dispatch solution")
        if record["SETTLEMENTDATE"] != end.strftime("%Y/%m/%d %H:%M:%S"):
            raise ValueError("Dispatch interval differs from filename")
        tables[table][region] = record

    if any(set(table) != set(REGIONS) for table in tables.values()):
        raise ValueError("Expected all five NEM regions in both price and demand tables")
    results = []
    for region in REGIONS:
        price = tables["PRICE"][region]
        demand = tables["REGIONSUM"][region]
        rrp, mw = float(price["RRP"]), float(demand["TOTALDEMAND"])
        if not math.isfinite(rrp) or not math.isfinite(mw):
            raise ValueError("Non-finite price or demand")
        if not price["PRICE_STATUS"].strip() or price["MARKETSUSPENDEDFLAG"] not in ("0", "1"):
            raise ValueError("Missing price status or unknown market suspension flag")
        results.append(dict(region=region, rrp_aud_per_mwh=rrp, total_demand_mw=mw,
                            price_status=price["PRICE_STATUS"], market_suspended=price["MARKETSUSPENDEDFLAG"] == "1"))
    return results


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=str.upper, choices=REGIONS, help="NEM region ID (default all)")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-electricity: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, end, serial = latest(nzfetch.fetch_text(INDEX, **FETCH))
        body, _, final = nzfetch.fetch_bytes(url, **FETCH)
        if final != url:
            raise ValueError("Unexpected dispatch report redirect")
        records = parse(unpack(body, url), end, serial)
        if not -timedelta(minutes=5) <= now() - end <= timedelta(minutes=10):
            return fail(5, f"Stale or future dispatch interval ending {end.isoformat()}")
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
    meta.update(total_regions=len(records), returned=len(selected), complete=True)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"AEMO dispatch ending {end.isoformat()} (AEST), {len(selected)}/5 regions, report complete")
        for r in selected:
            print(f"{r['region']}  {r['rrp_aud_per_mwh']} AUD/MWh  {r['total_demand_mw']} MW  "
                  f"{r['price_status']}  market suspended: {r['market_suspended']}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
