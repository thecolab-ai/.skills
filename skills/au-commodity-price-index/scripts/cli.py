#!/usr/bin/env python3
"""Read monthly Australian commodity price indexes from RBA Table I2."""
import argparse
import calendar
import csv
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.rba.gov.au"
OWNER = "Reserve Bank of Australia"
LICENCE = ("RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/). "
           "Other third-party terms apply.")
URL = f"https://{HOST}/statistics/tables/csv/i2-data.csv"
FIRST = "1982-07"
NOTE = ("Monthly average indexes, original series. Recent months are preliminary and may be revised. "
        "The spot variants use bulk commodity spot prices in place of export prices.")
CURRENCIES = {"AUD": ("AD", "A$"), "SDR": ("SDR", "SDR"), "USD": ("USD", "US$")}
GROUPS = {
    "AI": "Commodity prices",
    "RC": "Rural commodity prices",
    "NR": "Non-rural commodity prices",
    "BM": "Base metals prices",
    "BC": "Bulk commodities prices",
    "AIS": "Commodity prices (with bulk commodities spot prices)",
    "BCS": "Bulk commodities spot prices",
}
SERIES = {f"GRCP{group}{suffix}": (f"{name} – {symbol}", currency)
          for group, name in GROUPS.items() for currency, (suffix, symbol) in CURRENCIES.items()}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def header(rows):
    if next(rows, []) != ["I2 COMMODITY PRICES"]:
        raise ValueError("Unexpected commodity price table")
    headers = {}
    for key in ("Title", "Description", "Frequency", "Type", "Units", "Source", "Publication date", "Series ID"):
        row = next(rows, [])
        if len(row) != 22 or row[0] != key:
            raise ValueError("Changed I2 header")
        headers[key] = row[1:]
    if (headers["Series ID"] != list(SERIES) or headers["Title"] != [v[0] for v in SERIES.values()]
            or set(headers["Frequency"]) != {"Monthly"} or set(headers["Type"]) != {"Original"}
            or set(headers["Source"]) != {"RBA"}):
        raise ValueError("Changed series, frequency, basis or source")
    unit, = set(headers["Units"])
    match = re.fullmatch(r"Index, (20[0-9]{2})/([0-9]{2})=100", unit)
    if not match or (int(match[1]) + 1) % 100 != int(match[2]):
        raise ValueError("Inconsistent index base")
    stamp, = set(headers["Publication date"])
    published = datetime.strptime(stamp, "%d-%b-%Y").date()
    if datetime(int(match[1]) + 1, 6, 30).date() > published:
        raise ValueError("Future index base")
    return published, unit


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published, unit = header(rows)
    if published > today:
        raise ValueError("Future publication")
    # December's preliminary estimate can be published before the month ends.
    expected = published.replace(day=1)
    if published.month != 12 or published.day < 15:
        expected -= timedelta(days=1)
    latest = expected.isoformat()[:7]
    obs, skipped = {}, []
    previous = None
    for row in rows:
        day = datetime.strptime(row[0], "%d/%m/%Y").date()
        month = day.isoformat()[:7]
        if (day.day != calendar.monthrange(day.year, day.month)[1]
                or (previous is None and month != FIRST)
                or (previous and day.replace(day=1) - timedelta(days=1) != previous)):
            raise ValueError("Missing or repeated month end")
        previous = day
        if month > latest:
            if len(row) != 1:
                raise ValueError("Unexpected later observation")
            continue
        keys = list(SERIES)[:15] if month < "2009-01" else list(SERIES)
        values = {}
        if len(row) != len(keys) + 1:
            skipped.append(dict(month=month, series_id="all", reason="wrong row length"))
        else:
            for key, raw in zip(keys, row[1:]):
                if re.fullmatch(r"[0-9]{1,4}\.[0-9]", raw) and float(raw) > 0:
                    values[key] = float(raw)
                else:
                    skipped.append(dict(month=month, series_id=key, reason="unreadable index"))
        obs[month] = values
    if not obs.get(latest):
        raise ValueError("Missing latest month's indexes")
    return published, unit, obs, skipped


def lookup(args):
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("Use YYYY-MM")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, unit, obs, skipped = parse(text, today)
    latest = next(reversed(obs))
    month = args.month or latest
    if month not in obs:
        raise Invalid(f"Available months {FIRST} to {latest}")
    results = [dict(series_id=key, title=SERIES[key][0], currency=SERIES[key][1], index=value)
               for key, value in obs[month].items() if not args.currency or SERIES[key][1] == args.currency]
    if not results:
        raise ValueError("No verifiable indexes for this selection")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=latest)
    total = (5 if month < "2009-01" else 7) * (1 if args.currency else len(CURRENCIES))
    meta.update(month=month, published=published.isoformat(), unit=unit,
                attribution=f"Source: RBA {published.year}", returned=len(results),
                total_series=total, available_months=len(obs), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), note=NOTE)
    if (today - published).days > 50:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest recorded month")
    parser.add_argument("--currency", type=str.upper, choices=CURRENCIES)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        data = lookup(args)
    except (Invalid, ValueError, csv.Error, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify commodity prices: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | I2 {month} | {unit} | published {published}".format(**meta))
        print(f"{meta['source_url']} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total_series']} series, full CSV read")
        print(meta["note"])
        if meta["partial"]:
            print("Partial file. Skipped", meta["skipped_count"])
            for gap in meta["skipped"]:
                print(gap["month"], gap["series_id"], gap["reason"])
        for row in data["results"]:
            print(row["series_id"], row["title"], row["index"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
