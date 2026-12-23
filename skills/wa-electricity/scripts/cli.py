#!/usr/bin/env python3
"""Read AEMO's latest completed day of SWIS reference trading prices."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "/public/market-data/wemde/referenceTradingPrice/"
INDEX = "https://data.wa.aemo.com.au/public/market-data/wemde/referenceTradingPrice/current/"
FETCH = dict(allowed_hosts={"data.wa.aemo.com.au"}, timeout=10, max_bytes=100_000)
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
AWST = timezone(timedelta(hours=8))


def current_file(html, now):
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    links = [link for link in links if link != ROOT]
    if len(links) != 1 or not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Expected one current reference price file in a complete directory")
    match = re.fullmatch(ROOT + r"current/ReferenceTradingPrice_(\d{4}-\d{2}-\d{2})\.json", links[0])
    if not match:
        raise ValueError("Unrecognised reference price link")
    start = datetime.strptime(match[1], "%Y-%m-%d").replace(hour=8, tzinfo=AWST)
    end = start + timedelta(days=1)
    if not end <= now < end + timedelta(days=1):
        raise ValueError(f"Stale or future trading day ending {end.isoformat()}")
    return INDEX + links[0].split("/")[-1], start


def parse(payload, start):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ValueError("Missing price report")
    data = payload["data"]
    rows = data.get("referenceTradingPrices")
    if data.get("tradingDay") != start.date().isoformat():
        raise ValueError("Trading day differs from file name")
    if not isinstance(rows, list) or len(rows) != 48:
        raise ValueError("Expected exactly 48 half-hour prices")
    results = []
    for i, row in enumerate(rows):
        interval = (start + timedelta(minutes=30 * i)).isoformat()
        if not isinstance(row, dict) or row.get("tradingInterval") != interval:
            raise ValueError(f"Expected interval starting {interval}")
        price = row.get("referenceTradingPrice")
        if row.get("isPublished") is not True:
            raise ValueError(f"Unpublished interval at {interval}")
        if type(price) not in (int, float) or not math.isfinite(price):
            raise ValueError(f"Invalid price at {interval}")
        results.append({"interval_start": interval, "reference_trading_price_aud_per_mwh": price})
    return results


def now():
    return datetime.now(AWST)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"wa-electricity: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, start = current_file(nzfetch.fetch_text(INDEX, **FETCH), now())
        rows = parse(nzfetch.fetch_json(url, **FETCH), start)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid AEMO reply: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=rows[-1]["interval_start"])
    meta.update(trading_day=start.date().isoformat(), returned=len(rows), total=48, complete=True)
    if args.json:
        print(json.dumps(result_envelope(rows, meta), indent=2))
    else:
        print(f"AEMO SWIS trading day {meta['trading_day']} (48/48 intervals)")
        print("Interval start (AWST)   Reference trading price (AUD/MWh)")
        for row in rows:
            print(f"{row['interval_start'][:16].replace('T', ' ')}        "
                  f"{row['reference_trading_price_aud_per_mwh']}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
