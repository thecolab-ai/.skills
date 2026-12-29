#!/usr/bin/env python3
"""Read Ausgrid planned or unplanned outage listings in NSW."""
import argparse
from collections import Counter
import html
import re
import unicodedata
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.ausgrid.com.au/api/outages-map/outages/list?futureDayLimit=90"
PUBLISHER = "Ausgrid"
LICENCE = "© Ausgrid or its licensors. See Ausgrid website disclaimer for reuse restrictions."
NOTICE = ("Reported listings include past or cancelled events. Individual supply unknown. "
          "Customer counts cover the entire event. No independent coverage total.")
TYPES = {"unplanned": "U", "planned": "P"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request_key(url):
    parts = urlsplit(url)
    params = sorted(parse_qsl(parts.query, keep_blank_values=True))
    return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), params


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def time_utc(raw):
    if not isinstance(raw, str) or not raw.endswith("Z"):
        raise ValueError("Missing or unzoned Ausgrid date")
    return datetime.fromisoformat(raw[:-1] + "+00:00")


def event(row, updated, now, sydney):
    areas, status = row["Area"], row["PowerStatus"]
    if (not isinstance(areas, list) or not areas
            or not all(isinstance(a, str) and a.strip() for a in areas)):
        raise ValueError("Missing suburbs in outage list")
    if not isinstance(status, str) or not status.strip():
        raise ValueError("Missing outage status")
    status = status.strip()
    start = time_utc(row["StartDateTime"])
    count = row["AffectedCustomers"]
    if count is not None and (type(count) is not int or count < 0):
        raise ValueError("Invalid customer count")
    customers = None if count is None else "less than 10" if count < 10 else str(count)
    delay = row["DelayInHours"]
    if delay not in (0, None) or status in ("Delayed", "Extended"):
        raise ValueError("Delayed or extended schedule, check times directly on Ausgrid")
    end = time_utc(row["ActualRestoreTime"]) if row["ActualRestoreTime"] is not None else None
    eta = time_utc(row["EstRestTime"]) if row["EstRestTime"] is not None else None
    if (end and (end < start or end > now)) or (eta and eta < start):
        raise ValueError("Inconsistent event times")
    if status in ("Restored", "Completed") and not end:
        raise ValueError("Missing actual restoration time")
    if end or status == "Cancelled":
        eta = None
    elapsed = bool(eta and eta <= now)
    cause, reason = row.get("Cause"), row.get("Reason")
    if any(value is not None and not isinstance(value, str) for value in (cause, reason)):
        raise ValueError("Invalid cause or reason")
    return dict(suburbs=areas, reported_status=status, customers=customers,
                cause=cause or None, reason=reason or None,
                start=start.astimezone(sydney).isoformat(),
                estimated_finish=eta.astimezone(sydney).isoformat() if eta and not elapsed else None,
                estimate_elapsed=elapsed,
                restored_at=end.astimezone(sydney).isoformat() if end else None,
                updated_at=updated.astimezone(sydney).isoformat())


def parse(feed, kind, suburb, now):
    if not isinstance(feed, list):
        raise ValueError("Missing or changed Ausgrid list")
    if not feed:
        raise ValueError("Empty Ausgrid feed. Coverage unknown.")
    sydney = ZoneInfo("Australia/Sydney")
    ids = Counter(row["EventId"] for row in feed
                  if isinstance(row, dict) and type(row.get("EventId")) is int)
    stamps, selected, skipped = [], [], []
    requested, term = TYPES[kind], plain(suburb)
    total = 0
    for position, row in enumerate(feed, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError("Invalid event")
            code = row.get("OutageDisplayType")
            total += code == requested
            key = row.get("EventId")
            if type(key) is not int or ids[key] != 1 or code not in TYPES.values():
                raise ValueError("Missing or duplicate event ID or changed outage type")
            updated = time_utc(row["WhenUpdated"])
            if updated > now:
                raise ValueError("Future event update")
            details = event(row, updated, now, sydney)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            areas = row.get("Area") if isinstance(row, dict) else None
            names = [a for a in areas if isinstance(a, str)] if isinstance(areas, list) else []
            skipped.append(dict(row=position, suburbs=names, reason=str(exc)))
            continue
        stamps.append(updated)
        if code == requested and (not term or term in {plain(a) for a in details["suburbs"]}):
            selected.append(details)
    if total and not selected and not skipped:
        raise InputError("No exact suburb match for this type. Supply unknown. Omit --suburb to list areas.")
    return max(stamps, default=None), sorted(selected, key=lambda r: r["start"]), total, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--type", choices=TYPES, default="unplanned")
    parser.add_argument("--suburb", help="exact suburb, case insensitive")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None, meta=None):
        if "--json" in argv:
            meta = meta or provenance(URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            if meta and meta.get("partial"):
                print("Partial list. Skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
            print(f"nsw-ausgrid-outages: {message} ({URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        area = args.suburb.strip() if args.suburb is not None else None
        if area is not None and not plain(area):
            raise InputError("Area cannot be blank")
        feed = fetch_json(URL, timeout=10, max_bytes=6_000_000,
                          allowed_hosts={"www.ausgrid.com.au"})
        now = datetime.now(timezone.utc)
        stamp, rows, total, skipped = parse(feed, args.type, area, now)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid map response: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, ZoneInfoNotFoundError) as exc:
        return fail(6, f"Invalid Ausgrid feed data or missing time zone: {exc}")

    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=stamp.isoformat() if stamp else None)
    meta.update(source_events=len(feed), outage_type=args.type, type_total=total, returned=len(rows),
                paging_complete=True, notice=NOTICE, date_basis="Newest verified event update across both types",
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if not rows and skipped:
        return fail(6, "No verified match in incomplete Ausgrid list. Supply unknown.", meta=meta)
    if not total:
        meta["notice"] += " No outages listed for this selection. Supply unknown."
    if stamp and now - stamp > timedelta(hours=2):
        meta["notice"] += " Newest event update is over two hours old. Current coverage unknown."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{LICENCE}\n{meta['notice']}")
        print(f"Newest event update {meta.get('latest_data', 'unknown')}. Showing {len(rows)}/{total} {args.type} "
              f"entries from one list of {len(feed)}. Times in Sydney.")
        if skipped:
            print("Partial list. Skipped", len(skipped), skipped)
        for r in rows:
            print(f"{', '.join(r['suburbs'])} | {r['reported_status']} | {r['customers'] or 'unknown'} customers")
            if r["cause"]:
                print("  Cause", r["cause"])
            if r["reason"]:
                print("  Reason", r["reason"])
            finish = "elapsed" if r["estimate_elapsed"] else r["estimated_finish"] or "unknown"
            print(f"  Start {r['start']} | updated {r['updated_at']}")
            if r["restored_at"]:
                print(f"  Restored {r['restored_at']}")
            elif r["reported_status"] != "Cancelled":
                print(f"  Estimated finish {finish}")
        print(f"Retrieved {meta['retrieved_at']} from {URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
