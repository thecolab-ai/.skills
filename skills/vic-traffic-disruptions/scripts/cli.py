#!/usr/bin/env python3
"""Read a VicTraffic notice by ID or search a limited set of suggestions."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "api.traffic.transport.vic.gov.au"
API = f"https://{HOST}/disruptions/query"
OWNER = "VicTraffic, Department of Transport and Planning © State of Victoria"
NOTICE = ("Reported notices only, possibly historical or interstate. Current conditions unknown. "
          "Work can be intermittent within the dates. See description for hours.")
ID_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_-]{0,119}"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def timestamp(value):
    if not isinstance(value, str) or not value.endswith("Z") or "T" not in value:
        raise ValueError("expected UTC timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def field(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("unexpected notice field")
    return " ".join(value.split()) or None


def notice(item, now):
    d = item["data"]
    key = d["id"]
    if (not re.fullmatch(ID_PATTERN, key) or key != item["disruptionId"]
            or d["status"] != item["status"] or d["type"] != "Disruption"):
        raise ValueError("inconsistent notice")
    lon, lat = d["location"]
    if type(lon) not in (int, float) or type(lat) not in (int, float):
        raise ValueError("unexpected map point")
    if lon == lat == 0:
        lon = lat = None
    elif not (110 < lon < 155 and -45 < lat < -9):
        raise ValueError("unexpected map point")
    updated = timestamp(d["updated"])
    start = timestamp(d["start"])
    end = timestamp(d["end"]) if d.get("end") else None
    if updated > now + timedelta(minutes=5) or (end and end < start):
        raise ValueError("unexpected notice dates")
    if item.get("resolvedAt"):
        timestamp(item["resolvedAt"])
    zone = ZoneInfo("Australia/Melbourne")
    row = {k: field(d.get(k)) for k in ("source", "closedRoadName", "srns", "status", "eventType", "eventSubtype",
                                         "kind", "impactType", "eventDueTo", "from", "to", "direction",
                                         "delay", "lanesImpacted")}
    row["description"] = field(html.unescape(re.sub(r"<[^>]+>", " ", d.get("description") or "")))
    if not all(row[k] for k in ("status", "eventType", "closedRoadName", "source")):
        raise ValueError("missing notice details")
    row.update(id=key, link="https://traffic.transport.vic.gov.au/disruptions/" + key,
               longitude=lon, latitude=lat, updated=d["updated"], resolvedAt=item.get("resolvedAt"),
               start=d["start"], end=d.get("end") or None, start_victoria=start.astimezone(zone).isoformat(),
               end_victoria=end.astimezone(zone).isoformat() if end else None,
               past_end=end < now if end else None, update_over_24h_old=now - updated > timedelta(days=1))
    return row


def lookup(args):
    if args.id is not None:
        if not re.fullmatch(ID_PATTERN, args.id):
            raise Invalid("expected a VicTraffic disruption ID")
        params = dict(id=args.id, expanded="true")
    else:
        term = args.search.strip()
        if not term.isprintable() or not 3 <= len(term) <= 100:
            raise Invalid("expected a search of 3 to 100 characters")
        params = dict(term=term, expanded="true", limit=10)
    url = API + "?" + urlencode(params)
    page = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    if ("error" in page or page["meta"]["next"] is not None or not isinstance(page["items"], list)
            or len(page["items"]) > (1 if args.id else 10)):
        raise ValueError("unexpected response or paging")
    if not page["items"]:
        raise Invalid("no matching notice returned, conditions unknown")
    rows, skipped, unlocated = [], [], []
    seen = set()
    now = datetime.now(timezone.utc)
    for position, item in enumerate(page["items"], 1):
        try:
            row = notice(item, now)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            key = item.get("disruptionId") if isinstance(item, dict) else None
            skipped.append(key if isinstance(key, str) and re.fullmatch(ID_PATTERN, key) else f"item {position}")
            continue
        if row["id"] in seen or (args.id and args.id != row["id"]):
            raise ValueError("duplicate or unrelated notice")
        seen.add(row["id"])
        if row["longitude"] is None:
            unlocated.append(row["id"])
            if args.bbox:
                continue
        elif args.bbox:
            w, s, e, n = args.bbox
            if not (w <= row["longitude"] <= e and s <= row["latitude"] <= n):
                continue
        rows.append(row)
    location_note = ""
    if args.bbox and unlocated:
        location_note = " Box filter excluded notices with unknown coordinates: " + ", ".join(unlocated)
    if not rows:
        if skipped:
            raise ValueError("cannot confirm matching notices, unreadable: " + ", ".join(skipped) + "." + location_note)
        raise Invalid("no confirmed points inside box, conditions unknown." + location_note)
    latest = max(rows, key=lambda row: timestamp(row["updated"]))["updated"]
    meta = provenance(url, OWNER, latest_data=latest)
    meta.update(total=1 if args.id else None, returned=len(rows), received=len(page["items"]),
                paging_complete=bool(args.id), partial=not args.id, skipped=skipped, skipped_count=len(skipped),
                warning=NOTICE if args.id else "Partial search suggestions only, total unknown. " + NOTICE,
                unlocated=unlocated, timezone="Australia/Melbourne", coordinates="WGS84 longitude, latitude in degrees")
    meta["warning"] += location_note
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=None if r["longitude"] is None else
                                      dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in rows], meta)
    return result_envelope(rows, meta)


def display(result):
    m = result["meta"]
    print(OWNER, "| retrieved", m["retrieved_at"], m["source_url"])
    print(m["returned"], "of", m["received"], "returned by VicTraffic |", m["warning"])
    if m["skipped"]:
        print("Unreadable notices skipped:", ", ".join(m["skipped"]))
    for r in result["results"]:
        print(r["closedRoadName"], r["eventType"], r["status"], r["impactType"] or "impact unknown",
              r["source"], r["link"], sep=" | ")
        print("Victoria time", r["start_victoria"], "to", r["end_victoria"] or "unknown",
              "(past end)" if r["past_end"] else "", "| updated", r["updated"],
              "(over 24h old)" if r["update_over_24h_old"] else "")
        for k in ("from", "to", "direction", "delay", "lanesImpacted", "resolvedAt"):
            if r[k]:
                print(k, r[k])
        print(r["description"] or "Description unknown")
        if r["longitude"] is None:
            print("Coordinates unknown")
        else:
            print("WGS84", r["longitude"], r["latitude"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--search", help="road or place, 3 to 100 characters")
    choice.add_argument("--id")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, "Cannot confirm VicTraffic notices: " + str(exc), provenance(API, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
