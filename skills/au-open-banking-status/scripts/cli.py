#!/usr/bin/env python3
"""Read one Australian bank's Open Banking status or outage schedule."""
import argparse
import html
import json
import re
import sys
import unicodedata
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
ALIASES = {
    "australia and new zealand banking group": "anz",
    "cba": "commbank", "comm bank": "commbank", "commonwealth bank": "commbank",
    "commonwealth bank of australia": "commbank",
    "national australia bank": "nab", "westpac banking corporation": "westpac",
}
SCOPE = "Bank-reported CDR APIs only. General banking and individual connection status unknown."
# Only the smallest unit may have a fractional part.
DURATION = re.compile(
    r"P(?:\d+(?:[.,]\d+)?W|(?:\d+(?:[.,]\d+(?=D$))?D)?"
    r"(?:T(?:\d+(?:[.,]\d+(?=H$))?H)?(?:\d+(?:[.,]\d+(?=M$))?M)?(?:\d+(?:[.,]\d+)?S)?)?)"
)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def bank_code(value):
    name = plain(value)
    return ALIASES.get(name, name)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def unique_fields(pairs):
    # Keep an ambiguous object distinct from any valid JSON type. This
    # invalidates a duplicate schedule key, but isolates a single bad notice.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        return tuple(pairs)
    return fields


def fetch_json(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=True, **options)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect, cannot verify requested data")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def timestamp(value):
    # CDR DateTimeString requires RFC 3339. fromisoformat alone can silently
    # carry excess offset minutes into the hours or supply missing seconds.
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:[0-5]\d)",
            value, re.ASCII):
        raise ValueError("Invalid bank timestamp")
    value = value.upper()
    # Parse at microsecond precision on Python 3.10, preserving the original in output.
    value = re.sub(r"\.(\d+)(?=Z$|[+-]\d{2}:\d{2}$)",
                   lambda match: "." + match[1][:6].ljust(6, "0"), value)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Missing timezone")
    return parsed


def explanation(row):
    if row.get("explanation") is not None and not isinstance(row["explanation"], str):
        raise ValueError("Invalid explanation")


def parse(reply, url, owner, outages):
    if (not isinstance(reply, dict) or set(reply) - {"data", "links", "meta"} or reply.get("meta", {}) != {}
            or reply["links"] not in ({"self": url}, {"self": url + "/"})
            or not isinstance(reply["data"], dict)):
        raise ValueError("Unexpected or paginated service response")
    data = reply["data"]
    meta = provenance(url, owner)
    meta.update(scope=SCOPE, paging="single unpaged response")
    now = datetime.now(timezone.utc)
    if outages:
        if set(data) != {"outages"}:
            raise ValueError("Unrecognised outage schedule")
        rows = data["outages"]
        if not isinstance(rows, list):
            raise ValueError("Invalid schedule")
        valid, skipped = [], []
        for index, row in enumerate(rows, 1):
            try:
                timestamp(row["outageTime"])
                if row.get("isPartial") is None:
                    row["isPartial"] = False
                duration = row["duration"]
                if (not DURATION.fullmatch(duration) or duration.endswith(("P", "T"))
                        or not re.search("[1-9]", duration) or type(row["isPartial"]) is not bool):
                    raise ValueError("Invalid duration or partial indicator")
                explanation(row)
            except (ValueError, KeyError, TypeError, OverflowError):
                skipped.append(index)
                continue
            valid.append(row)
        if rows and not valid:
            raise ValueError("No readable outage notices")
        rows = valid
        meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped_notices=skipped)
        meta.update(notices=len(rows), source_updated="unknown",
                    notice="Schedule only. Past entries can remain and future coverage is unknown.")
        if rows:
            meta["latest_start"] = max((row["outageTime"] for row in rows), key=timestamp)
            if timestamp(meta["latest_start"]) < now:
                meta["notice"] = "All readable start times are past. Current and future impact unknown."
        else:
            meta["notice"] = "No planned outages listed. Planned outages unknown."
        if skipped:
            meta["notice"] += f" Partial schedule. Skipped {len(skipped)} (notice numbers) " + ", ".join(map(str, skipped))
        return result_envelope([{"outages": rows}] if rows else [], meta)

    if set(data) - {"status", "updateTime", "explanation", "detectionTime", "expectedResolutionTime"}:
        raise ValueError("Unrecognised status response")
    if data["status"] not in ("OK", "PARTIAL_FAILURE", "UNAVAILABLE", "SCHEDULED_OUTAGE"):
        raise ValueError("Unknown bank status")
    updated = timestamp(data["updateTime"])
    explanation(data)
    for key in ("detectionTime", "expectedResolutionTime"):
        if data.get(key) is not None:
            timestamp(data[key])
    meta.update(latest_data=data["updateTime"], notice="Last reported status only. Current impact unknown.")
    if updated > now + timedelta(minutes=5) or updated < now - timedelta(days=1):
        meta["time_warning"] = "Bank update is over 24 hours old or in the future. Freshness unknown."
    return result_envelope([data], meta)


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("bank", choices=BANKS, type=bank_code, help="bank code or full name, including CBA")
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
        reply = fetch_json(url, headers={"x-v": "1"}, accept="application/json",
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
