#!/usr/bin/env python3
"""Read Essential Energy's current or future map feed with optional locality labels."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.essentialenergy.com.au"
ROOT = "https://www.essentialenergy.com.au"
MAP = ROOT + "/outages-and-faults/power-outages"
URL = ROOT + "/api/outagedata/current"
FUTURE = ROOT + "/api/outagedata/future"
LABELS = ROOT + "/Assets/kmz/cache/locations-api.txt"
OWNER = "Essential Energy"
LICENCE = "© Essential Energy. General information only. No open licence identified."
NOTICE = ("Marker labels can be absent or cover part of an outage. "
          "End times and estimates do not confirm restoration. Individual property supply unknown. "
          "Essential Energy outages 13 20 80.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def damaged(text):
    # JSON escapes can introduce unpaired surrogates even in valid UTF-8.
    return re.search(r"[\ufffd\ud800-\udfff]", text) is not None


def labels(text, skipped=None):
    if skipped is None:
        skipped = []
    result = {}
    first_line = {}
    for number, line in enumerate(text.splitlines(), 1):
        location, _, value = line.partition("|")
        if (not re.fullmatch(r"-?\d+(?:\.\d+)?,\d+(?:\.\d+)?", location)
                or "|" in value or value.count(",") != 1 or not all(plain(p) for p in value.split(","))
                or "\ufffd" in value):
            skipped.append(f"label line {number}")
            continue
        if location in result:
            if result[location] and result[location] != value.strip():
                skipped.append(f"label line {first_line[location]}")
                result[location] = None
            skipped.append(f"label line {number}")
            continue
        first_line[location] = number
        result[location] = value.strip()
    if not any(result.values()):
        raise ValueError("No verifiable locality labels")
    return result


def marker_label(points, names):
    # The website looks up the mean marker position, rounded like JavaScript Math.round.
    if not isinstance(points, list):
        raise ValueError("Missing point list")
    if not points:
        return None
    lon = lat = 0.0
    for x, y in points:
        if (type(x) not in (int, float) or type(y) not in (int, float)
                or not 110 <= x <= 160 or not -45 <= y <= -10):
            raise ValueError("Unexpected point data")
        lon += x
        lat += y

    def key(total):
        scaled = total / len(points) * 10000
        return str(math.floor(scaled + 0.5) / 10000).removesuffix(".0")

    return names.get(f"{key(lat)},{key(lon)}")


def timestamp(value, zone):
    if value is None:
        return None
    when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if when.tzinfo is None:
        raise ValueError("Missing time offset")
    return when.astimezone(zone)


def incident(item, names, now, zone, status):
    if item["status"] != status or item["outageType"] not in ("Planned", "Unplanned"):
        raise ValueError("Changed outage classification")
    customers = item["customersAffected"]
    if customers is not None and (type(customers) is not int or customers < 0):
        raise ValueError("Invalid customer count")
    for field in ("reason", "additionalInfo"):
        value = item[field]
        if value is not None and (not isinstance(value, str) or damaged(value)):
            raise ValueError("Invalid incident text")
    updated = timestamp(item["lastUpdated"], zone)
    start = timestamp(item["startTime"], zone)
    end = timestamp(item["endTime"], zone)
    estimate = timestamp(item["estimatedRestoreTime"], zone)
    if not updated or updated > now + timedelta(minutes=5):
        raise ValueError("Missing or future incident update")
    if start and end and end.timestamp() < start.timestamp():
        raise ValueError("Inverted incident times")
    warnings = []
    if status == "Future" and start and start <= now:
        warnings.append("Scheduled start has passed while still listed as Future.")
    if end and end < now:
        warnings.append(f"Past end time while still listed as {status}.")
    if estimate and estimate < now:
        warnings.append("Restoration estimate has passed.")
    if status == "Current" and updated < now - timedelta(hours=3):
        warnings.append("Incident last updated more than three hours ago.")
    return dict(incident_id=item["incidentId"], outage_type=item["outageType"], source_status=item["status"],
                map_label=marker_label(item["coordinates"], names), customers_affected=customers,
                reason=item["reason"] or None, additional_info=item["additionalInfo"] or None,
                start_time=start and start.isoformat(), source_end_time=end and end.isoformat(),
                estimated_restore_time=estimate and estimate.isoformat(),
                last_updated=updated.isoformat(), warnings=warnings)


def parse(data, names, now, status="Current", skipped=None):
    if not isinstance(data, list):
        raise ValueError("Changed outage feed. Outages unknown")
    if skipped is None:
        skipped = []
    entries = {}
    zone = ZoneInfo("Australia/Sydney")
    for number, item in enumerate(data, 1):
        ref = item.get("incidentId") if isinstance(item, dict) else None
        name = f"incident row {number}"
        if not isinstance(ref, str) or not plain(ref) or damaged(ref):
            skipped.append(name)
            continue
        name += f" ({ref})"
        try:
            row = incident(item, names, now, zone, status)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            skipped.append(name)
            continue
        # Typography folding is for searches only. Distinct published IDs
        # can otherwise be mistaken for conflicting copies of one incident.
        key = ref.strip().casefold()
        if key in entries:
            previous, original = entries[key]
            if previous is not None and previous != row:
                skipped.append(original)
                entries[key] = (None, original)
            skipped.append(name)
        else:
            entries[key] = (row, name)
    rows = [r for r, _ in entries.values() if r is not None]
    latest = max((datetime.fromisoformat(r["last_updated"]) for r in rows), default=None)
    return rows, latest


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        # Mark just this record invalid. Never choose between duplicate fields.
        return {"incidentId": record.get("incidentId")} if sum(k == "incidentId" for k, _ in pairs) == 1 else None
    return record


def fetch(url, *, as_json):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=4_000_000,
        accept="application/json,*/*" if as_json else "*/*", expect_json=as_json)
    if final != url:
        raise ValueError("Redirect changed the requested source or search parameters")
    text = body.decode("utf-8", errors="replace")
    return json.loads(text, object_pairs_hook=unique_fields) if as_json else text


def lookup(args, meta):
    term = plain(args.label) if args.label is not None else None
    ref = plain(args.incident) if args.incident is not None else None
    if term == "" or ref == "":
        raise InputError("Supply a label fragment or complete incident ID")
    suffix = f"?v={int(time.time() // 120)}"
    status = "Future" if args.future else "Current"
    meta.update(source_url=(FUTURE if args.future else URL) + suffix, labels_url=LABELS + suffix,
                feed=status, notice=f"{status} feed only. {NOTICE}")
    data = fetch(meta["source_url"], as_json=True)
    if not isinstance(data, list) or not data:
        raise ValueError(f"Missing or unverified {status} outage data. Supply unknown.")
    time.sleep(2)
    skipped = []
    try:
        names = labels(fetch(meta["labels_url"], as_json=False), skipped)
        now = datetime.now(timezone.utc)
        rows, latest = parse(data, names, now, status, skipped)
    finally:
        meta.update(skipped=len(skipped), skipped_records=skipped)
        if skipped:
            meta["notice"] += f" Incomplete results. Skipped {len(skipped)}: {', '.join(skipped)}."
    if not rows:
        raise ValueError(f"No verifiable {status} incidents. Supply unknown.")
    candidates = rows
    if ref:
        # Resolve against all published IDs. A skipped exact match must not
        # redirect the query to a different incident with similar spelling.
        ids = {item["incidentId"].strip().casefold() for item in data
               if isinstance(item, dict) and isinstance(item.get("incidentId"), str)}
        exact = args.incident.strip().casefold()
        keys = {exact} if exact in ids else {key for key in ids if plain(key) == ref}
        if len(keys) > 1:
            raise InputError("Ambiguous incident ID. Use the exact published spelling.")
        candidates = [r for r in rows if r["incident_id"].strip().casefold() in keys]
    if args.type:
        candidates = [r for r in candidates if args.type == r["outage_type"].lower()]
    matches = [r for r in candidates if not term or term in plain(r["map_label"] or "")]
    missing = sum(not r["map_label"] for r in rows)
    meta.update(latest_data_meaning=f"Newest valid incident update in {status} feed",
                retrieved_at=now.isoformat().replace("+00:00", "Z"), timezone="Australia/Sydney",
                total=len(data), returned=len(matches), without_label=missing, paging_complete=not skipped)
    meta["latest_data"] = latest.isoformat()
    if not matches and skipped:
        raise ValueError("Skipped records could hide matching incidents. Supply unknown.")
    if not matches and term and any(not r["map_label"] for r in candidates):
        raise ValueError("Missing map labels. Matching incidents and supply unknown.")
    if not matches:
        raise InputError(f"No match in the {status} feed. {missing} entries lack labels. Supply unknown.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--label", help="part of a published marker label")
    parser.add_argument("--incident", help="full incident ID")
    parser.add_argument("--future", action="store_true", help="read the Future tab instead of Current")
    parser.add_argument("--type", choices=("planned", "unplanned"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(FUTURE if "--future" in argv else URL, OWNER, licence=LICENCE)
    meta.update(notice=NOTICE, map_url=MAP)
    try:
        data = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        data = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        data = error_envelope(6, f"Cannot verify Essential Energy feed: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if meta.get("skipped"):
            print(meta["notice"], file=sys.stderr)
    else:
        print(f"{LICENCE}\n{MAP}\nNewest incident update {meta.get('latest_data', 'unknown')} · retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} entries · {meta['without_label']} without labels. {meta['notice']}")
        for row in data["results"]:
            print(f"\n{row['incident_id']} · {row['outage_type']} · {row['map_label'] or 'unknown label'}")
            for key in ("customers_affected", "reason", "start_time", "estimated_restore_time",
                        "source_end_time", "last_updated", "additional_info"):
                print(key.replace("_", " "), row[key] if row[key] is not None else "unknown")
            for message in row["warnings"]:
                print(message)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
