#!/usr/bin/env python3
"""Read groups on Jemena's Victorian electricity outage map."""
import argparse
from collections import Counter
import re
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

URL = "https://poweroutages.jemena.com.au/data/all-outages.json"
PUBLISHER = "Jemena"
LICENCE = "© Jemena. Personal non-commercial use only, subject to terms of use."
NOTICE = ("Times interpreted in Australia/Melbourne. Counts apply to each group across its listed suburbs. "
          "Groups can overlap. Do not sum. Individual supply unknown. Estimates may change.")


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


def local_time(raw, fmt="%Y-%m-%dT%H:%M:%S"):
    dt = datetime.strptime(raw, fmt).replace(tzinfo=ZoneInfo("Australia/Melbourne"))
    if dt.utcoffset() != dt.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent Melbourne time at daylight saving change")
    return dt


def update_time(raw):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:[0-5]\d)?", raw):
        raise ValueError("Invalid LastUpdatedTime")
    stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = local_time(raw, "%Y-%m-%dT%H:%M:%S.%f" if "." in raw else "%Y-%m-%dT%H:%M:%S")
    return stamp.astimezone(timezone.utc)


def field(record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Invalid {key}")
    return value.strip()


def map_group(event, row, history, now):
    # The map takes restoration group properties from the area when present.
    props = (row.get("ImpactedAreaGeoJson") or {}).get("properties") or {} if history else {}
    count = props.get("customersOff") or row["ImpactedCustomers"]
    if type(count) is not int or count < 0:
        raise ValueError("Invalid group customer count")
    if count == 1:
        return None
    location = row["Location"]
    if not location or location["Latitude"] is None or location["Longitude"] is None:
        return None
    raw_end = props.get("restoreTime") or row["RestorationTime"]
    end = local_time(raw_end) if raw_end else None
    if end and now - end > timedelta(hours=24):
        return None
    if history and not end:
        raise ValueError("Restored group missing restoration time")
    raw_start = props.get("startTime") or row.get("StartTime")
    start = local_time(raw_start) if raw_start else None
    if end and (end > now or (start and end < start)):
        raise ValueError("Inconsistent restoration time")
    source = None
    if not end:
        if row.get("EstimatedRestorationTime"):
            source = "EstimatedRestorationTime"
        elif row.get("PlannedEndTime"):
            source = "PlannedEndTime"
        elif "EstimatedRestorationTime" not in row and "PlannedEndTime" not in row:
            raise ValueError("Missing both restoration fields")
    raw_estimate = row[source] if source else None
    estimate = local_time(raw_estimate) if raw_estimate else None
    areas = []
    if not isinstance(row["ImpactedSuburbs"], list) or not row["ImpactedSuburbs"]:
        raise ValueError("Missing affected suburbs")
    for entry in row["ImpactedSuburbs"]:
        code = str(entry["PostCode"])
        if not code.isdecimal() or len(code) != 4:
            raise ValueError("Invalid postcode")
        areas.append(dict(suburb=field(entry, "SuburbName"), postcode=code))
    return dict(areas=areas, outage_type=event["Type"], impacted_customers=count, start=raw_start,
                restored_at=raw_end or None, estimated_restoration=raw_estimate or None,
                estimate_source=source, estimate_elapsed=estimate <= now if estimate else None)


def parse(feed, area, now):
    if not isinstance(feed, list) or not feed:
        raise ValueError("Empty or changed Jemena response")
    groups, stamps, skipped = [], [], []
    ids = Counter(e["EventId"].strip() for e in feed if isinstance(e, dict) and isinstance(e.get("EventId"), str))
    for position, event in enumerate(feed, 1):
        try:
            if ids[field(event, "EventId")] != 1:
                raise ValueError("Duplicate outage")
            stamp = update_time(field(event, "LastUpdatedTime"))
            if stamp > now:
                raise ValueError("Future LastUpdatedTime")
            if field(event, "Status") == "Cancelled":
                continue
            if event["Type"] not in ("Planned", "Unplanned"):
                raise ValueError("Unknown Jemena outage type")
            history = event["History"]
            if history is not None and not isinstance(history, list):
                raise ValueError("Malformed outage history")
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            skipped.append(dict(position=position, reason=str(exc) if isinstance(exc, ValueError) else "Invalid event"))
            continue
        for index, row in enumerate([event, *(history or [])]):
            try:
                group = map_group(event, row, index != 0, now)
            except (ValueError, KeyError, AttributeError, TypeError, OverflowError):
                skipped.append(dict(position=position, group=index, reason="Invalid outage group"))
                continue
            if group:
                stamps.append(stamp)
                groups.append(dict(group, event_updated_at=stamp.isoformat()))
    if not groups:
        raise ValueError("No verifiable outage groups. Supply unknown.")
    selected = [g for g in groups if not area or any(
        (plain(area) == plain(a["suburb"]) or area == a["postcode"]) for a in g["areas"])]
    if not selected and skipped:
        raise ValueError("No verified match on incomplete map. Supply unknown.")
    if not selected:
        raise InputError("No matching suburb or postcode on map. Supply unknown. Omit --area to list groups.")
    return max(stamps), selected, len(groups), skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="exact town name or four-digit postcode")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"vic-jemena-outages: {message} ({URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        area = args.area.strip() if args.area is not None else None
        if area is not None and not plain(area):
            raise InputError("Area cannot be blank")
        feed = nzfetch.fetch_json(URL, timeout=10, max_bytes=2_000_000,
                                  allowed_hosts={"poweroutages.jemena.com.au"})
        now = datetime.now(timezone.utc)
        stamp, rows, total, skipped = parse(feed, area, now)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked, try an Australian connection: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid map response, Australian access may be required: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, AttributeError, TypeError, OverflowError, ZoneInfoNotFoundError) as exc:
        return fail(6, f"Invalid Jemena map data or missing time zone: {exc}")

    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=stamp.isoformat())
    meta.update(total_groups=total, returned=len(rows), paging_complete=True, notice=NOTICE,
                event_timezone="Australia/Melbourne", partial=bool(skipped),
                skipped=skipped, skipped_count=len(skipped))
    if any(now - datetime.fromisoformat(r["event_updated_at"]) > timedelta(minutes=20) for r in rows):
        meta["notice"] += " Stale map updates over 20 minutes old. Current status unknown."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{LICENCE}\n{meta['notice']}")
        print(f"Latest visible map update {stamp.isoformat()}. Showing {len(rows)}/{total} groups in one response.")
        if skipped:
            print("Partial. Skipped", len(skipped), skipped)
        for r in rows:
            areas = ", ".join(f"{a['suburb']} {a['postcode']}" for a in r["areas"])
            print(f"{r['outage_type']} | {areas} | {r['impacted_customers']} customers | start {r['start'] or 'unknown'}")
            print("  Map update", r["event_updated_at"])
            if r["restored_at"]:
                print(f"  Restored {r['restored_at']}")
            else:
                elapsed = " (elapsed)" if r["estimate_elapsed"] else ""
                label = "Planned end" if r["estimate_source"] == "PlannedEndTime" else "Estimated restoration"
                print(f"  {label} {r['estimated_restoration'] or 'unknown'}{elapsed}")
        print(f"Retrieved {meta['retrieved_at']} from {URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
