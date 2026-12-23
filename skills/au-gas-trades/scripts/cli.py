#!/usr/bin/env python3
"""Read daily Gas Supply Hub transaction summaries from NEMWeb."""
import argparse
from decimal import Decimal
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

INDEX = "https://nemweb.com.au/Reports/Current/GSH/GSH_Daily_Trans_Summary/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
WARNING = ("Published transaction summary only. Delivery periods can overlap. Do not combine quantities. "
           "Missing locations have unknown volumes.")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=10, allowed_hosts={"nemweb.com.au"}, max_bytes=1_000_000)
REPORT = re.compile(r"/Reports/CURRENT/GSH/GSH_Daily_Trans_Summary/PUBLIC_DAILYTRANSACTIONSUMMARY_(\d{8})_(\d{16})\.zip", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def latest(html):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete transaction summary directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    reports = []
    for path in links:
        if path.upper() == "/REPORTS/CURRENT/GSH":
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in transaction summary directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO transaction summary reports listed")
    stamp, serial, path = max(reports)
    return "https://nemweb.com.au" + path, datetime.strptime(stamp, "%Y%m%d").date(), serial


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 4_000_000:
            raise ValueError("Expected one matching transaction summary CSV up to 4 MB")
        return archive.read(files[0]).decode("utf-8-sig")


HEADER = ("I,GSH,TRANSACTION_SUMMARY,1,CURRENTDATE,PRODUCT_LOCATION,PRODUCT_TYPE,FROM_GAS_DATE,"
          "TO_GAS_DATE,HIGH_PRICE,LOW_PRICE,OPEN_PRICE,CLOSE_PRICE,VOLUME_WEIGHTED_AVERAGE_PRICE,"
          "TOTAL_QUANTITY,TOTAL_NUMBER_OF_TRADES,LASTCHANGED").split(",")


def gas_day(text):
    return datetime.strptime(text, "%Y/%m/%d 00:00:00").date()


def parse(text, stamp, serial, clock):
    rows = list(csv.reader(io.StringIO(text), strict=True))
    if (len(rows) < 3 or rows[0][:5] != ["C", "NEMP.WORLD", "GSH_DAILY_TRANS_SUMMARY", "AEMO", "PUBLIC"]
            or rows[0][7:8] != [serial] or rows[1] != HEADER or rows[-1] != ["C", "END OF REPORT", str(len(rows))]):
        raise ValueError("Wrong or incomplete GSH report")
    issued = datetime.strptime(" ".join(rows[0][5:7]), "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
    if issued.date() != stamp or not timedelta(0) <= clock - issued <= timedelta(hours=26):
        raise ValueError("Stale, future or mismatched summary timestamp")
    data = {}
    for row in rows[2:-1]:
        if row[:4] != ["D", "GSH", "TRANSACTION_SUMMARY", "1"] or len(row) != len(HEADER):
            raise ValueError("Unexpected transaction table or row width")
        raw, code, product, first, last = row[4:9]
        start, end = gas_day(first), gas_day(last)
        key = (code, product, start, end)
        if (gas_day(raw) != stamp or not code.strip() or not product.startswith("Gas - NG ")
                or start > end or key in data):
            raise ValueError("Unknown product, date, location or duplicate summary")
        high, low, opened, close, vwap, quantity, trades, change = row[9:]
        updated = datetime.strptime(change, "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
        if (updated > issued or not re.fullmatch(r"[1-9][0-9]*", trades)
                or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", quantity) or Decimal(quantity) <= 0):
            raise ValueError("Invalid change time, quantity or trade count")
        if (not all(re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", p) for p in row[9:14])
                or not all(Decimal(low) <= Decimal(p) <= Decimal(high) for p in (opened, close, vwap))):
            raise ValueError("Invalid or inconsistent price")
        data[key] = dict(location=code, product=product, from_gas_date=start.isoformat(), to_gas_date=end.isoformat(),
                         high_aud_per_gj=high, low_aud_per_gj=low, open_aud_per_gj=opened, close_aud_per_gj=close,
                         vwap_aud_per_gj=vwap, total_quantity_gj=quantity, trades=int(trades),
                         last_changed=updated.isoformat())
    if not data:
        raise ValueError("No trade summaries published, volumes unknown")
    return list(data.values()), issued


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="exact product location in the report, default all")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-trades: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, stamp, serial = latest(nzfetch.fetch_text(INDEX, **FETCH))
        body, _, final = nzfetch.fetch_bytes(url, **FETCH)
        if final != url:
            raise ValueError("Unexpected report redirect")
        records, issued = parse(unpack(body, url), stamp, serial, now())
        selected = [r for r in records if args.location is None or r["location"].casefold() == args.location.casefold()]
        if not selected:
            raise InputError("No such location in this summary. Available: " +
                             ", ".join(sorted({r["location"] for r in records})))
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=issued.isoformat())
    meta.update(report_date=stamp.isoformat(), total=len(records), returned=len(selected),
                paging_complete=True, warning=WARNING)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"AEMO GSH issued {issued.isoformat()} AEST | {len(selected)}/{len(records)} summaries")
        print(WARNING)
        print("Location | Product | Delivery gas dates | Trades | Quantity GJ | Open / High / Low / Close / VWAP AUD/GJ")
        for r in selected:
            prices = " / ".join(r[k + "_aud_per_gj"] for k in ("open", "high", "low", "close", "vwap"))
            print(f"{r['location']} | {r['product']} | {r['from_gas_date']} to {r['to_gas_date']} | "
                  f"{r['trades']} | {r['total_quantity_gj']} | {prices}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
