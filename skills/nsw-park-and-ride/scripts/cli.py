#!/usr/bin/env python3
"""Read NSW Park&Ride reports for personal trip planning."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "transportnsw.info"
PAGE = f"https://{HOST}/travel-info/ways-to-get-around/drive/parking/transport-parkride-car-parks"
QUERY = """query getLocations {
  result: widgets {
    pnrLocations {
      id name spots occupancy messageDate
      location { suburb address }
    }
  }
}"""
URL = f"https://{HOST}/api/graphql?" + urlencode({"operationName": "getLocations", "query": QUERY})
ZONE = "Australia/Sydney"
LICENCE = "© Transport for NSW. Personal trip planning only. No commercial use."
NOTE = "Reported spaces can change. Availability unknown for readings over 15 minutes old or unverifiable."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def reading_time(raw, zone):
    if not isinstance(raw, str) or "T" not in raw:
        raise ValueError("missing timestamp")
    stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        first = stamp.replace(tzinfo=zone, fold=0)
        second = stamp.replace(tzinfo=zone, fold=1)
        if first.utcoffset() != second.utcoffset():
            raise ValueError("ambiguous or nonexistent Sydney time")
        stamp = first
    return stamp.astimezone(timezone.utc)


def label(raw):
    return raw.strip() if isinstance(raw, str) and "\ufffd" not in raw else ""


def parse(payload, query, meta, now):
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("Park&Ride query failed or returned incomplete data")
    try:
        rows = payload["data"]["result"]["pnrLocations"]
    except (TypeError, KeyError):
        raise ValueError("Unexpected Park&Ride feed structure")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing Park&Ride locations")
    zone = ZoneInfo(ZONE)
    results, skipped, seen, stamps = [], [], set(), []
    unknown = 0
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            skipped.append(f"row {i} is not a location")
            continue
        name, key = label(row.get("name")), label(row.get("id"))
        location = row.get("location")
        suburb = label(location.get("suburb")) if isinstance(location, dict) else ""
        if not name or not key or key in seen or not suburb:
            skipped.append(f"row {i} {name or key} missing name, suburb or unique ID")
            continue
        seen.add(key)
        if query and not any(query.casefold() in text.casefold() for text in (name, suburb)):
            continue
        spots, occupied = row.get("spots"), row.get("occupancy")
        if type(spots) is not int or spots < 0:
            spots = None
        record = dict(id=key, name=name, suburb=suburb, address=label(location.get("address")) or None,
                      capacity=spots, reported_at=None, age_seconds=None, occupied=None, available=None)
        try:
            stamp = reading_time(row.get("messageDate"), zone)
            age = (now - stamp).total_seconds()
            record.update(reported_at=stamp.astimezone(zone).isoformat(), age_seconds=int(age))
            if age < 0:
                raise ValueError("future reading")
            stamps.append(stamp)
            if age > 900:
                raise ValueError("reading older than 15 minutes")
            if not spots or type(occupied) is not int or not 0 <= occupied <= spots:
                raise ValueError("missing or inconsistent space counts")
            record.update(occupied=occupied, available=spots-occupied)
        except (ValueError, OverflowError) as exc:
            unknown += 1
            record["unknown_reason"] = str(exc)
        results.append(record)
    if not seen:
        raise ValueError("No verifiable Park&Ride locations. " + skipped[0])
    meta.update(total=len(rows), returned=len(results), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped or unknown), unknown_count=unknown, query=query,
                time_zone=ZONE, units="parking spaces", paging_complete=True, note=NOTE)
    if not results:
        raise Invalid("No matching Park&Ride car park name or suburb in readable reports")
    if stamps:
        meta["latest_data"] = max(stamps).astimezone(zone).isoformat()
    return result_envelope(results, meta)


def run(argv):
    meta = provenance(PAGE, "Transport for NSW", licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Car park name or suburb fragment")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not 2 <= len(args.query.strip()) <= 100:
            raise Invalid("Enter 2 to 100 characters of a car park name or suburb")
        data = nzfetch.fetch_json(URL, headers={"Content-Type": "application/json"},
                                  allowed_hosts={HOST}, timeout=12, max_bytes=200_000)
        now = datetime.now(timezone.utc)
        meta = provenance(PAGE, "Transport for NSW", licence=LICENCE, retrieved_at=now.isoformat())
        return parse(data, args.query.strip() if args.query else None, meta, now)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing system time zone data for {ZONE}", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    doc = run(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, PAGE, "retrieved", m["retrieved_at"])
        print(m["returned"], "matches of", m["total"], "car parks.", NOTE)
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for row in doc["results"]:
            print(row["name"], row["address"] or "", row["suburb"], row["reported_at"] or "time unknown")
            if row["available"] is None:
                print("Availability unknown.", row["unknown_reason"])
            else:
                print(row["available"], "spaces available,", row["occupied"], "occupied of", row["capacity"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
