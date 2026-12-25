#!/usr/bin/env python3
"""Read AEMO's SWIS operational demand and signed withdrawal in MW."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal/"
LIVE = ROOT + "realTime/OperationalDemandAndWithdrawalEstimate.json"
FETCH = dict(allowed_hosts={"data.wa.aemo.com.au"}, timeout=10, max_bytes=100_000)
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
AWST = timezone(timedelta(hours=8))


def reading(item, start=None):
    if not isinstance(item, dict):
        raise ValueError("Missing or invalid demand reading")
    suffix = "Estimate" if start is None else ""
    demand = item.get("operationalDemand" + suffix)
    withdrawal = item.get("operationalWithdrawal" + suffix)
    if any(type(n) not in (int, float) or not math.isfinite(n) for n in (demand, withdrawal)):
        raise ValueError("Missing or invalid MW")
    stamp = item.get("asAtTimeStamp")
    if not isinstance(stamp, str) or not stamp.endswith("+08:00") or datetime.fromisoformat(stamp).isoformat() != stamp:
        raise ValueError("Invalid as-at time or offset")
    if start is not None:
        if item.get("dispatchInterval") != start.isoformat() or stamp != (start + timedelta(minutes=5)).isoformat():
            raise ValueError("Missing, repeated or unexpected interval")
    return dict(as_at=stamp, start=start.isoformat() if start else None,
                operational_demand_mw=demand, operational_withdrawal_mw=withdrawal)


def parse(text, start, current):
    payload = empty_page.no_error(json.loads(text))
    if (not isinstance(payload, dict) or any(payload.get(k) != [] for k in ("errors", "warnings", "infos"))
            or not isinstance(payload.get("data"), dict)):
        raise ValueError("Incomplete report or AEMO warnings")
    data = payload["data"].get("data")
    if start is None:
        row = reading(data)
        age = current - datetime.fromisoformat(row["as_at"])
        if age < timedelta(0):
            raise ValueError("Future estimate at " + row["as_at"])
        return [row]
    if not isinstance(data, list) or len(data) != 288:
        raise ValueError("Expected a complete 288-interval file")
    return [reading(item, start + timedelta(minutes=5*i)) for i, item in enumerate(data)]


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
    parser.add_argument("--day", help="completed trading day YYYY-MM-DD, default live estimate")
    parser.add_argument("--start", help="interval start on trading day, HH:MM AWST")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    url = LIVE

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"wa-electricity-demand: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        start = None
        if args.day is not None:
            try:
                start = datetime.strptime(args.day, "%Y-%m-%d").replace(hour=8, tzinfo=AWST)
            except ValueError:
                raise InputError("Expected --day YYYY-MM-DD")
            if start.date().isoformat() != args.day or start < datetime(2023, 10, 1, tzinfo=AWST) or start > now() - timedelta(days=1):
                raise InputError("Choose a completed trading day from 2023-10-01 in YYYY-MM-DD format")
            url = ROOT + f"dailyFiles/OperationalDemandAndWithdrawal_{args.day}.json"
        if args.start is not None and (not start or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][05]", args.start)):
            raise InputError("Provide --day and a five-minute start HH:MM AWST")
        rows = parse(nzfetch.fetch_text(url, **FETCH, same_page=True), start, now())
        selected = [r for r in rows if not args.start or r["start"][11:16] == args.start]
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        if start is not None and exc.status == 404:
            return fail(5, "AEMO report unavailable, daily files can lag the trading day", exc.retry_after)
        if isinstance(exc, nzfetch.UnexpectedReply):
            return fail(6, f"Invalid AEMO reply: {exc}")
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, ArithmeticError, RecursionError) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    kind = "five-minute average" if start else "live estimate"
    if not start and now() - datetime.fromisoformat(rows[0]["as_at"]) > timedelta(minutes=3):
        kind = "Estimate over three minutes old. Current demand and withdrawal unknown"
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=rows[-1]["as_at"])
    meta.update(trading_day=args.day, kind=kind, timezone="AWST (UTC+08:00)",
                total=len(rows), returned=len(selected), paging_complete=True)
    if args.json:
        print(json.dumps(result_envelope(selected, meta)))
    else:
        print(f"AEMO SWIS {kind} | {len(selected)}/{len(rows)} readings AWST")
        for r in selected:
            prefix = f"From {r['start']} " if start else ""
            print(f"{prefix}as at {r['as_at']} | operational demand {r['operational_demand_mw']} MW | "
                  f"operational withdrawal {r['operational_withdrawal_mw']} MW")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
