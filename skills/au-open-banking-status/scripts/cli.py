#!/usr/bin/env python3
"""Read one Australian bank's Open Banking status or outage schedule."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BANKS = {
    "anz": ("ANZ", "https://api.anz"),
    "commbank": ("CommBank", "https://api.commbank.com.au/public"),
    "nab": ("NAB", "https://openbank.api.nab.com.au"),
    "westpac": ("Westpac", "https://digital-api.westpac.com.au"),
}
SCOPE = "Bank-reported CDR APIs only. General banking and individual connection status unknown."
DURATION = re.compile(r"P(?:\d+D)?(?:T(?:\d+H)?(?:\d+M)?(?:\d+(?:\.\d+)?S)?)?")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def timestamp(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("Invalid bank timestamp")
    # Parse at microsecond precision on Python 3.10, preserving the original in output.
    value = re.sub(r"\.(\d+)(?=Z$|[+-]\d{2}:\d{2}$)",
                   lambda match: "." + match[1][:6].ljust(6, "0"), value)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Missing timezone")
    return parsed


def explanation(row):
    if "explanation" in row and not isinstance(row["explanation"], str):
        raise ValueError("Invalid explanation")


def parse(reply, url, owner, outages):
    if (not isinstance(reply, dict) or reply.get("errors") or reply.get("meta", {}) != {}
            or reply["links"] != {"self": url} or not isinstance(reply["data"], dict)):
        raise ValueError("Unexpected or paginated service response")
    data = reply["data"]
    meta = provenance(url, owner)
    meta.update(scope=SCOPE, paging="single unpaged response")
    now = datetime.now(timezone.utc)
    if outages:
        rows = data["outages"]
        if not isinstance(rows, list):
            raise ValueError("Invalid schedule")
        for row in rows:
            timestamp(row["outageTime"])
            duration = row["duration"]
            if (not DURATION.fullmatch(duration) or duration.endswith(("P", "T"))
                    or not re.search("[1-9]", duration) or type(row["isPartial"]) is not bool):
                raise ValueError("Invalid duration or partial indicator")
            explanation(row)
        meta.update(notices=len(rows), source_updated="unknown",
                    notice="Schedule only. Past entries can remain and future coverage is unknown.")
        if rows:
            meta["latest_start"] = max((row["outageTime"] for row in rows), key=timestamp)
            if timestamp(meta["latest_start"]) < now:
                meta["notice"] = "All listed start times are past. Current and future impact unknown."
        else:
            meta["notice"] = "Bank returned an empty schedule. Planned outages unknown."
        return result_envelope([{"outages": rows}], meta)

    if data["status"] not in ("OK", "PARTIAL_FAILURE", "UNAVAILABLE", "SCHEDULED_OUTAGE"):
        raise ValueError("Unknown bank status")
    updated = timestamp(data["updateTime"])
    explanation(data)
    for key in ("detectionTime", "expectedResolutionTime"):
        if key in data:
            timestamp(data[key])
    meta.update(latest_data=data["updateTime"], notice="Last reported status only. Current impact unknown.")
    if updated > now or updated < now - timedelta(days=1):
        meta["time_warning"] = "Bank update is over 24 hours old or in the future. Freshness unknown."
    return result_envelope([data], meta)


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("bank", choices=BANKS, type=str.lower)
    parser.add_argument("--outages", action="store_true", help="read scheduled notices instead of status")
    parser.add_argument("--json", action="store_true", help="compact JSON")
    owner, url = "Australian Open Banking", BANKS["anz"][1] + "/cds-au/v1/discovery/status"

    def fail(code, message, retry=None):
        print(json.dumps(error_envelope(code, message, provenance(url, owner), retry_after=retry)))
        return code

    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return fail(2, str(exc))

    owner, root = BANKS[args.bank]
    url = root + "/cds-au/v1/discovery/" + ("outages" if args.outages else "status")
    try:
        reply = nzfetch.fetch_json(url, headers={"x-v": "1"}, accept="application/json",
                                   timeout=12, max_bytes=1_000_000, allowed_hosts=[urlsplit(url).hostname])
        answer = parse(reply, url, owner, args.outages)
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return fail(6, f"Invalid {owner} Open Banking response: {exc}")
    print(json.dumps(answer, indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
