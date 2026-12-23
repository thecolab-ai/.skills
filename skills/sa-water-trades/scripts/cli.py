#!/usr/bin/env python3
"""Read South Australian River Murray monthly allocation trade summaries."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
SOURCE_URL = "https://apps.waterconnect.sa.gov.au/dewcharts/water-trades-allocation-charts.html"
PUBLISHER = "South Australian Department for Environment and Water"
LICENCE = "WaterConnect, CC BY 4.0 with exceptions."
DATA_URL = "https://apps.waterconnect.sa.gov.au/dewnrchartsservice/data.ashx?view=598C4010-29BD-456A-AE37-CA50DD9EC53C"
MONTHS = "Jul Aug Sep Oct Nov Dec Jan Feb Mar Apr May Jun".split()
TITLES = [
    "Number of Trades", "Within", "Into", "Out of", "Total", "Net (Into)", "Cumulative net (into)",
    "Volume Traded (ML)", "Within", "Into", "Out of", "Total", "Net into", "Cumulative net (into)",
    "Price Data", "Median Price ($/ML)", "Volume Weighted Average Price ($/ML)", "Total Value ($`000)",
]
NOTE = ("Approved trades within, into and out of zone 12. Prices exclude zero-price trades and "
        "use applicant data. Volumes include environmental trades. No exact update time is published.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_date():
    return datetime.now(ZoneInfo("Australia/Adelaide")).date()


def water_year(today):
    return today.year if today.month >= 7 else today.year - 1


def classify(data):
    if not isinstance(data, list) or not data:
        raise ValueError("Expected the complete WaterConnect summary array")
    seasons = {}
    for row in data:
        if not isinstance(row, dict) or set(row) != {"ID", "Title", "Total", "yy", *MONTHS}:
            raise ValueError("Invalid summary columns")
        if not all(isinstance(v, str) for v in row.values()) or not re.fullmatch(r"[0-9]{2}", row["yy"]):
            raise ValueError("Unexpected season or value type")
        rows = seasons.setdefault(2000 + int(row["yy"]), {})
        index = row["ID"]
        if not re.fullmatch(r"[1-9]|1[0-8]", index) or int(index) in rows or row["Title"] != TITLES[int(index)-1]:
            raise ValueError("Changed or duplicate trade metric")
        rows[int(index)] = row
    if any(len(rows) != len(TITLES) for rows in seasons.values()):
        raise ValueError("Incomplete set of trade metrics")
    return seasons


def value(text, signed=False):
    if not re.fullmatch(r"-?[0-9]{1,14}" if signed else r"[0-9]{1,14}", text):
        raise ValueError("Missing or unexpected numerical trade value")
    return int(text)


def read_season(rows, start, today):
    results = []
    count_sum = 0
    for offset, label in enumerate(MONTHS):
        period = f"{start + (offset >= 6)}-{(offset + 6) % 12 + 1:02d}"
        v = {i: value(row[label], i in (6, 7, 13, 14)) for i, row in rows.items()}
        if v[5] != v[2] + v[3] + v[4]:
            raise ValueError("Trade counts do not reconcile")
        count_sum += v[5]
        if period > today.isoformat()[:7]:
            if any(v[i] for i in (5, 12, 16, 17)):
                raise ValueError("Unexpected trades in a future period")
            continue
        if not v[5] and any(v[i] for i in (9, 10, 11, 12, 16, 17)):
            raise ValueError("Trade counts missing for published activity")
        results.append(dict(
            month=period, partial=period == today.isoformat()[:7], activity_reported=bool(v[5]),
            trade_count=v[5] or None, volume_ml=v[12] if v[5] else None,
            within_ml=v[9] if v[5] else None, into_ml=v[10] if v[5] else None,
            out_of_ml=v[11] if v[5] else None, net_into_ml=v[13] if v[5] else None,
            median_aud_per_ml=v[16] or None, vwap_aud_per_ml=v[17] or None))
    if count_sum != value(rows[5]["Total"]):
        raise ValueError("Missing monthly trades or inconsistent season total")
    return results


def lookup(month=None):
    today = local_date()
    current = water_year(today)
    if month:
        if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", month):
            raise InputError("Supply a month as YYYY-MM")
        start = water_year(datetime.strptime(month, "%Y-%m"))
        if month > today.isoformat()[:7] or start < current - 7:
            raise InputError("Choose an elapsed or current month in the last eight water seasons")
    elif month is not None:
        raise InputError("Missing month, use YYYY-MM")
    else:
        start = current
    data = nzfetch.fetch_json(DATA_URL, allowed_hosts={"apps.waterconnect.sa.gov.au"},
                              timeout=30, max_bytes=300_000)
    seasons = classify(data)
    if current not in seasons or max(seasons) != current:
        raise ValueError("Missing current water year or unexpected future season")
    if start not in seasons:
        raise ValueError("Requested water year missing from WaterConnect")
    recent = read_season(seasons[current], current, today)
    activity = [row["month"] for row in recent if row["activity_reported"]]
    if not activity or activity[-1] < recent[-2:][0]["month"]:
        raise ValueError("No recent reported trades. Check the WaterConnect dashboard.")
    rows = recent if start == current else read_season(seasons[start], start, today)
    selected = [r for r in rows if not month or r["month"] == month]
    if not any(r["activity_reported"] for r in selected):
        raise ValueError("All-zero activity cells. Cannot distinguish missing data from no trades.")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=activity[-1])
    meta.update(data_url=DATA_URL, water_year=f"{start}-{start+1}", timezone="Australia/Adelaide",
                total_elapsed_months=len(rows), returned=len(selected), paging_complete=True,
                note=NOTE, unknown="Null means unavailable. All-zero months are unconfirmed.")
    return result_envelope(selected, meta)


def display(data):
    meta = data["meta"]
    print(f"{PUBLISHER} | River Murray allocation trades | {meta['water_year']}")
    print(f"{meta['returned']}/{meta['total_elapsed_months']} months | latest activity {meta['latest_data']}")
    print(f"{meta['note']} {meta['unknown']}")
    for row in data["results"]:
        label = row["month"] + (" (partial)" if row["partial"] else "")
        if not row["activity_reported"]:
            print(f"{label} | activity unknown")
            continue
        print(f"{label} | {row['trade_count']} trades | {row['volume_ml']} ML | "
              f"median {row['median_aud_per_ml'] or 'unknown'} AUD/ML | VWAP {row['vwap_aud_per_ml'] or 'unknown'} AUD/ML")
        print(f"  ML within {row['within_ml']}, into {row['into_ml']}, out {row['out_of_ml']}, net into {row['net_into_ml']}")
    print(f"{SOURCE_URL} | retrieved {meta['retrieved_at']} | {LICENCE}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, defaults to current water year through this month")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.month)
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        else:
            code = 2 if isinstance(exc, InputError) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"WaterConnect: {message}", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
