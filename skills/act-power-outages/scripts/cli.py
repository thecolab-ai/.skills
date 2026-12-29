#!/usr/bin/env python3
"""Read recent Canberra electricity outages from the Evoenergy CSV."""
import unicodedata
import html
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.evoenergy.com.au/api/sitecore/Outage/ExportOutages"
PUBLISHER = "Evoenergy"
LICENCE = "© Evoenergy. Private download and display only, subject to fair dealing."
NOTICE = ("Export refresh time and coverage unknown. Some CSV entries may be absent from the map. "
          "Customer counts cover the whole event. Times interpreted as Canberra local time. "
          "Estimates do not confirm restoration or individual supply.")
COLUMNS = ("Outage Id", "Type", "Status Description", "Planned Start", "Planned Restoration",
           "Actual Start", "Expected Restoration", "Actual End", "Affected Customer Count",
           "Affected Suburbs", "Reason")
TIMES = {"Planned Start": "planned_start", "Planned Restoration": "planned_restoration",
         "Actual Start": "actual_start", "Expected Restoration": "expected_restoration",
         "Actual End": "actual_end"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_time(raw, fmt="%m/%d/%Y %I:%M:%S %p"):
    dt = datetime.strptime(raw, fmt).replace(tzinfo=ZoneInfo("Australia/Sydney"))
    if dt.utcoffset() != dt.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent Sydney time at daylight saving change")
    return dt


def event(row, current):
    key = row["Outage Id"].strip()
    areas = row["Affected Suburbs"].strip()
    status = row["Status Description"].strip()
    kind = row["Type"]
    if (not plain(key) or not plain(areas) or not status or kind not in ("planned", "unplanned")
            or any("\ufffd" in value for value in row.values())):
        raise ValueError("Invalid outage details")
    count = row["Affected Customer Count"]
    if count and not count.isdecimal():
        raise ValueError("Invalid customer count")
    dates = {key: local_time(row[col]) if row[col] else None for col, key in TIMES.items()}
    start, end = dates["actual_start"], dates["actual_end"]
    planned, restoration = dates["planned_start"], dates["planned_restoration"]
    if planned and restoration and restoration < planned:
        raise ValueError("Inverted planned times")
    if (not start and not planned) or (end and (not start or end < start)):
        raise ValueError("Missing start or inconsistent actual times")
    if status.casefold() in ("restored", "completed") and not end:
        raise ValueError("Missing actual end on a completed outage")
    if any(dt and dt > current for dt in (start, end)):
        raise ValueError("Future actual time")
    estimate = dates["expected_restoration"]
    return dict(outage_id=key, outage_type=kind, reported_status=status,
                affected_suburbs=areas, affected_customers=int(count) if count else None,
                reason=row["Reason"].strip() or None,
                **{k: v.isoformat() if v else None for k, v in dates.items()},
                estimate_elapsed=estimate <= current if estimate and not end else None)


def parse(text, suburb, current, incident=None, *, skipped=None):
    if skipped is None:
        skipped = []
    if not text.endswith("\n"):
        raise ValueError("Incomplete outage export")
    stream = io.StringIO(text)
    reader = csv.reader(stream, strict=True)
    if tuple(next(reader, ())) != COLUMNS:
        raise ValueError("Unexpected outage columns")
    events = {}
    ids = set()
    number = 1
    while True:
        # Keep valid quoted multiline fields. Recover at the next physical
        # line if an unterminated quote swallowed subsequent events.
        pos = stream.tell()
        number += 1
        try:
            fields = next(reader, None)
        except csv.Error:
            stream.seek(pos)
            stream.readline()
            reader = csv.reader(stream, strict=True)
            skipped.append(f"row {number}")
            continue
        if fields is None:
            break
        if not fields:
            continue
        key = fields[0].strip()
        ids.add(key)
        name = f"row {number}" + (f" ({key})" if key else "")
        try:
            row = event(dict(zip(COLUMNS, fields, strict=True)), current)
        except (ValueError, OverflowError):
            skipped.append(name)
            continue
        # Do not choose between conflicting versions of the same event.
        if key in events:
            previous, original = events[key]
            if previous is not None and previous != row:
                skipped.append(original)
                events[key] = (None, original)
            skipped.append(name)
        else:
            events[key] = (row, name)

    valid = [(r, name) for r, name in events.values() if r is not None]
    observations = [datetime.fromisoformat(r[k]) for r, _ in valid
                    for k in ("actual_start", "actual_end") if r[k]]
    # Preserve scheduled starts even on unplanned rows in a dated export.
    # Only planned events can stand alone without any actual times.
    rows = []
    for row, name in valid:
        if not observations and row["outage_type"] != "planned":
            skipped.append(name)
        else:
            rows.append(row)
    if not rows:
        if skipped:
            raise ValueError("No verifiable outage records. Coverage unknown.")
        return None, [], 0
    selected = rows
    if incident:
        # Include skipped IDs so a bad exact match cannot redirect the
        # query to a different event with similar spelling.
        exact = incident.strip()
        keys = {exact} if exact in ids else {key for key in ids if key.casefold() == exact.casefold()}
        if not keys:
            keys = {key for key in ids if plain(key) == plain(exact)}
        if len(keys) > 1:
            raise InputError("Ambiguous outage ID. Use the exact published spelling.")
        selected = [r for r in rows if r["outage_id"] in keys]
    if suburb:
        selected = [r for r in selected if plain(suburb) in
                    {plain(s) for s in re.split("[,;|]", r["affected_suburbs"])}]
    if not selected:
        if skipped:
            raise ValueError("Skipped records could hide a matching outage. Supply unknown.")
        raise InputError("No exact match in this export. Supply unknown. Omit filters to list events.")
    return max(observations, default=None), selected, len(rows) + len(skipped)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, timeout=18, max_bytes=1_000_000, allowed_hosts={"www.evoenergy.com.au"}, expect_json=False)
    if final != url:
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8-sig", errors="replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="exact suburb name")
    parser.add_argument("--incident", help="full outage ID, e.g. 'INC 123456789'")
    parser.add_argument("--json", action="store_true")

    skipped = []

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(URL, PUBLISHER, licence=LICENCE)
            meta.update(skipped=len(skipped), skipped_records=skipped)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"act-power-outages: {message} ({URL})", file=sys.stderr)
            if skipped:
                print(f"Skipped {len(skipped)}: {', '.join(skipped)}", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        area = args.suburb.strip() if args.suburb is not None else None
        if area is not None and not plain(area):
            raise InputError("Suburb cannot be blank")
        if args.incident is not None and not plain(args.incident):
            raise InputError("Incident cannot be blank")
        feed = fetch_page(URL)
        now = datetime.now(timezone.utc)
        stamp, rows, total = parse(feed, area, now, args.incident, skipped=skipped)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked, try an Australian connection: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid CSV response, Australian access may be required: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: try an Australian connection: {exc}", exc.retry_after)
    except (ValueError, csv.Error, KeyError, TypeError, OverflowError, ZoneInfoNotFoundError) as exc:
        return fail(6, f"Invalid Evoenergy export data or missing time zone: {exc}")

    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=stamp.isoformat() if stamp else None)
    meta.update(total_events=total, returned=len(rows), paging_complete=not skipped, notice=NOTICE,
                skipped=len(skipped), skipped_records=skipped,
                date_basis="Latest actual start or end among valid CSV records. Export time unknown.")
    if not total:
        meta["notice"] += " No outages listed. Supply unknown."
    if skipped:
        meta["notice"] += f" Incomplete results. Skipped {len(skipped)}: {', '.join(skipped)}."
    if stamp and now - stamp > timedelta(days=3):
        meta["notice"] += " Latest actual event is over three days old. Current status unknown."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{LICENCE}\n{meta['notice']}")
        print(f"Latest actual event time {meta.get('latest_data', 'unknown')}. Showing {len(rows)}/{total} events in one CSV.")
        for r in rows:
            count = r["affected_customers"] if r["affected_customers"] is not None else "unknown"
            print(f"{r['outage_id']} {r['outage_type']} | {r['affected_suburbs']} | {count} customers | "
                  f"{r['reported_status']}")
            print("  Reason", r["reason"] or "unknown")
            for label, key in TIMES.items():
                suffix = " (elapsed)" if key == "expected_restoration" and r["estimate_elapsed"] else ""
                print(f"  {label} {r[key] or 'unknown'}{suffix}")
        print(f"Retrieved {meta['retrieved_at']} from {URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
