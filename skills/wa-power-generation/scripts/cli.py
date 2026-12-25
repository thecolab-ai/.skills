#!/usr/bin/env python3
"""Read AEMO's latest published SWIS facility energy quantities."""
import argparse
import json
from decimal import Decimal
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "/public/market-data/wemde/facilityScada/"
INDEX = "https://data.wa.aemo.com.au/public/market-data/wemde/facilityScada/current/"
FETCH = dict(allowed_hosts={"data.wa.aemo.com.au"}, timeout=10, max_bytes=100_000)
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
AWST = timezone(timedelta(hours=8))


def current_file(html, now):
    empty_page.whole_list(html)
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    links = [link for link in links if link != ROOT]
    if len(links) != 1 or not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Expected one current facility SCADA file in a complete directory")
    match = re.fullmatch(ROOT + r"current/SCADA_(\d{4}-\d{2}-\d{2})\.json", links[0])
    if not match:
        raise ValueError("Unrecognised facility SCADA link")
    start = datetime.strptime(match[1], "%Y-%m-%d").replace(hour=8, tzinfo=AWST)
    end = start + timedelta(days=1)
    if now < end:
        raise ValueError(f"Future trading day ending {end.isoformat()}")
    return INDEX + links[0].split("/")[-1], start


PERIODS = 288
MIN_FACILITIES = 78
WARNING = ("Signed facility SCADA energy, not settlement data. Coverage outside this report unknown. "
           "Whole-day figures sum the reported values including negatives.")


def parse(text, start):
    payload = empty_page.no_error(json.loads(text, parse_float=Decimal, parse_int=Decimal))
    if (not isinstance(payload, dict) or any(payload.get(k) != [] for k in ("errors", "warnings", "infos"))
            or not isinstance(payload.get("data"), dict)
            or set(payload["data"]) != {"facilityScadaDispatchIntervals"}):
        raise ValueError("Incomplete facility data or AEMO warnings")
    rows = payload["data"]["facilityScadaDispatchIntervals"]
    if not isinstance(rows, list):
        raise ValueError("Missing interval list")
    stamps = [(start + timedelta(minutes=5*i)).isoformat() for i in range(PERIODS)]
    valid = set(stamps)
    facilities = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid SCADA row")
        code, stamp, energy = row.get("code"), row.get("dispatchInterval"), row.get("quantity")
        if (not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9_]+", code)
                or not isinstance(stamp, str) or stamp not in valid):
            raise ValueError("Unknown facility format or unexpected interval")
        if (not isinstance(energy, Decimal) or not energy.is_finite() or energy.adjusted() > 5
                or energy.as_tuple().exponent < -18):
            raise ValueError("Invalid or missing interval energy")
        series = facilities.setdefault(code, {})
        if stamp in series:
            raise ValueError(f"Duplicate interval for {code}")
        series[stamp] = energy
    if len(facilities) < MIN_FACILITIES or any(set(s) != valid for s in facilities.values()):
        raise ValueError("Incomplete facilities or dispatch intervals")
    return facilities, stamps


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
    parser.add_argument("--facility", type=str.upper, help="exact WEM facility code, default all")
    parser.add_argument("--start", help="one interval starting HH:MM AWST, default whole-day energy")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"wa-power-generation: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, start = current_file(nzfetch.fetch_text(INDEX, **FETCH, same_page=True), now())
        body = nzfetch.fetch_text(url, max_bytes=5_000_000, allowed_hosts=FETCH["allowed_hosts"], timeout=20, same_page=True)
        facilities, stamps = parse(body, start)
        if args.facility is not None and args.facility not in facilities:
            raise InputError("Unknown facility. Omit --facility to see the codes in this report.")
        times = [s for s in stamps if args.start is None or s[11:16] == args.start]
        if not times:
            raise InputError("Choose a five-minute start HH:MM AWST such as 08:05")
        rows = [dict(facility=code, signed_mwh=format(sum(series[t] for t in times), "f"))
                for code, series in facilities.items() if args.facility is None or code == args.facility]
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid AEMO reply: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, ArithmeticError, RecursionError) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    end = datetime.fromisoformat(times[-1]) + timedelta(minutes=5)
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=stamps[-1])
    meta.update(trading_day=start.date().isoformat(), returned=len(rows), total=len(facilities),
                intervals=len(times), first_start=times[0], end_exclusive=end.isoformat(),
                complete=True, warning=WARNING)
    if now() - (start + timedelta(days=1)) >= timedelta(hours=30):
        meta["warning"] += " Trading day ended at least 30 hours ago. Later data unknown."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"AEMO SWIS trading day {meta['trading_day']} | {len(rows)} of {len(facilities)} facilities, "
              f"complete file | {len(times)} intervals from {times[0]} to {end.isoformat()} AWST (exclusive)")
        print(meta["warning"])
        for row in rows:
            print(f"{row['facility']} | {row['signed_mwh']} MWh")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
