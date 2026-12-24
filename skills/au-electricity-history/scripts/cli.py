#!/usr/bin/env python3
"""Read the latest AEMO NEM completed trading day from NEMWeb."""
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

INDEX = "https://nemweb.com.au/Reports/Current/Public_Prices/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
REGIONS = ("NSW1", "QLD1", "SA1", "TAS1", "VIC1")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=18, allowed_hosts={"nemweb.com.au"}, max_bytes=3_000_000)
REPORT = re.compile(r"/Reports/CURRENT/Public_Prices/PUBLIC_PRICES_(\d{12})_(\d{14})\.zip", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def latest(html, requested, current):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete price directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    reports = []
    for path in links:
        if path.upper() in ("/REPORTS/CURRENT", "/REPORTS/CURRENT/PUBLIC_PRICES/DUPLICATE"):
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in price directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO price reports listed")
    index = {}
    for stamp, serial, path in reports:
        if not stamp.endswith("0000"):
            raise ValueError("Check trading day filename")
        day = datetime.strptime(stamp, "%Y%m%d%H%M").date()
        published = datetime.strptime(serial, "%Y%m%d%H%M%S").replace(tzinfo=AEST)
        if day in index and published == index[day][0]:
            raise ValueError("Repeated price report")
        if day not in index or published > index[day][0]:
            index[day] = published, path
    newest = max(index)
    expected = current.date() - timedelta(days=1 if current.hour >= 5 else 2)
    if newest != expected and not (current.hour == 4 and newest == current.date() - timedelta(days=1)):
        raise ValueError("Stale or future price directory")
    day = requested or newest
    if day not in index:
        if min(index) < day < newest:
            raise ValueError("Missing daily report within directory range")
        raise InputError(f"Choose a trading day from {min(index)} to {newest}")
    issued, path = index[day]
    first = datetime(day.year, day.month, day.day, 4, 5, tzinfo=AEST)
    if issued < first + timedelta(hours=23, minutes=55) or issued > current + timedelta(minutes=5):
        raise ValueError("Unexpected report issue time")
    return "https://nemweb.com.au" + path, first, issued


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 20_000_000:
            raise ValueError("Expected one matching price CSV up to 20 MB")
        return archive.read(files[0]).decode("utf-8-sig")


STEP = timedelta(minutes=5)
WARNING = ("AEMO next-day snapshot. Prices can be revised. RRP in AUD/MWh, total demand in MW. "
           "Trading day runs from 04:00 to 04:00 AEST. Times are interval ends. "
           "Ties show the first occurrence.")


def parse(text, first, issued):
    reader = csv.reader(io.StringIO(text), strict=True)
    expected = ["C", "NEMP.WORLD", "PRICES", "AEMO", "PUBLIC",
                issued.strftime("%Y/%m/%d"), issued.strftime("%H:%M:%S")]
    if next(reader, [])[:7] != expected:
        raise ValueError("Unexpected report or timestamp")
    headers = {}
    versions = {"2": {}, "3": {}}
    for count, row in enumerate(reader, 2):
        if row == ["C", "END OF REPORT", str(count)]:
            if next(reader, None) is not None:
                raise ValueError("Trailing report data")
            break
        if (len(row) < 4 or row[0] not in ("D", "I") or row[1:3] != ["DREGION", ""]
                or row[3] not in versions):
            raise ValueError("Unexpected daily price format")
        version = row[3]
        if row[0] == "I":
            if version in headers or len(set(row[4:])) != len(row[4:]):
                raise ValueError("Duplicate header or column")
            headers[version] = row[4:]
            continue
        rec = dict(zip(headers[version], row[4:], strict=True))
        end = datetime.strptime(rec["SETTLEMENTDATE"], "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
        region = rec["REGIONID"]
        if rec["RUNNO"] != "1" or rec["INTERVENTION"] != "0":
            raise ValueError("Multiple runs or intervention, daily comparison unavailable")
        if (region not in REGIONS or (end, region) in versions[version] or not rec["APCFLAG"].isdigit()
                or rec["MARKETSUSPENDEDFLAG"] not in ("0", "1")):
            raise ValueError("Invalid region, repeated interval or missing price flags")
        price, demand = float(rec["RRP"]), float(rec["TOTALDEMAND"])
        if not math.isfinite(price) or not math.isfinite(demand):
            raise ValueError("Invalid price or demand")
        versions[version][end, region] = dict(interval_end=end.isoformat(), rrp_aud_per_mwh=price,
                                              total_demand_mw=demand, apc_flag=int(rec["APCFLAG"]),
                                              market_suspended=rec["MARKETSUSPENDEDFLAG"] == "1")
    else:
        raise ValueError("Missing or incorrect record count")
    rows = versions["3"]
    if len(rows) != len(REGIONS) * 288 or versions["2"] != rows:
        raise ValueError("Missing intervals or conflicting price report versions")
    return {r: [rows[first + i * STEP, r] for i in range(288)] for r in REGIONS}


def summary(region, rows, end):
    if end:
        row, = [r for r in rows if r["interval_end"][11:16] == end]
        return dict(region=region, **row)
    return dict(region=region, intervals=len(rows),
                minimum_price=min(rows, key=lambda x: x["rrp_aud_per_mwh"]),
                maximum_price=max(rows, key=lambda x: x["rrp_aud_per_mwh"]),
                peak_demand=max(rows, key=lambda x: x["total_demand_mw"]),
                negative_price_intervals=sum(r["rrp_aud_per_mwh"] < 0 for r in rows),
                suspended_intervals=sum(r["market_suspended"] for r in rows),
                nonzero_apc_intervals=sum(r["apc_flag"] != 0 for r in rows))


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=str.upper, choices=REGIONS)
    parser.add_argument("--day", help="Trading day YYYY-MM-DD, default most recent completed report")
    parser.add_argument("--end", help="Five-minute interval end HH:MM AEST")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.end is not None and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5][05]", args.end):
        raise InputError("Expected HH:MM on a five-minute boundary")
    if args.day is not None:
        try:
            day = datetime.strptime(args.day, "%Y-%m-%d").date()
            if day.isoformat() != args.day:
                raise ValueError
            args.day = day
        except ValueError:
            raise InputError("Expected trading day YYYY-MM-DD")
    return args


def now():
    return datetime.now(AEST)


def display(label, row):
    print(label, row["interval_end"], "|", row["rrp_aud_per_mwh"], "AUD/MWh |", row["total_demand_mw"],
          "MW | APC flag", row["apc_flag"], "| suspended", row["market_suspended"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = INDEX
    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-electricity-history: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = arguments(argv)
        url, first, issued = latest(nzfetch.fetch_text(INDEX, **FETCH), args.day, now())
        body, _, final = nzfetch.fetch_bytes(url, **FETCH)
        if final != url:
            raise ValueError("Unexpected daily price report redirect")
        records = parse(unpack(body, url), first, issued)
        selected = [summary(r, rows, args.end) for r, rows in records.items() if not args.region or r == args.region]
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, KeyError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=issued.isoformat())
    meta.update(trading_day=first.date().isoformat(), total=len(records), returned=len(selected),
                intervals_per_region=288, paging_complete=True, warning=WARNING)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print("AEMO trading day", meta["trading_day"], "| issued", meta["latest_data"],
              "|", len(selected), "of", len(records), "regions | 288 intervals each")
        print(WARNING)
        for row in selected:
            if args.end:
                display(row["region"], row)
            else:
                print(row["region"], "| negative intervals", row["negative_price_intervals"],
                      "| suspended", row["suspended_intervals"], "| nonzero APC", row["nonzero_apc_intervals"])
                for label in ("minimum_price", "maximum_price", "peak_demand"):
                    display(label, row[label])
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
