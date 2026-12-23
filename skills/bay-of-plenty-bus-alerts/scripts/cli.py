#!/usr/bin/env python3
"""Canonical Python CLI for bay-of-plenty-bus-alerts."""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://www.baybus.co.nz/alerts"
PUBLISHER = "Bay of Plenty Regional Council Toi Moana"
LICENCE = "© Bay of Plenty Regional Council Toi Moana. Personal, informational and non-commercial use only. Third-party rights excluded."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


FEED = "https://www.baybus.co.nz/api/v1/gtfs-rt/servicealerts"
ROUTES = "https://www.baybus.co.nz/api/v1/gtfs/routes"


def required(obj, key):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing or invalid {key}")
    return value.strip()


def items(value, name):
    if not isinstance(value, list) or not value or not all(isinstance(v, dict) for v in value):
        raise ValueError(f"empty or invalid {name}, coverage unknown")
    return value


def local(epoch):
    if type(epoch) is not int or not 0 < epoch < 4102444800:
        raise ValueError("invalid Baybus timestamp")
    return datetime.fromtimestamp(epoch, NZ).isoformat()


def english(alert, field):
    translations = items(alert[field]["translation"], field)
    en = [required(t, "text") for t in translations if t.get("language") == "en"]
    if len(en) != 1:
        raise ValueError(f"missing or ambiguous English {field}")
    return en[0]


def route_index(routes):
    index = {}
    for route in items(routes, "routes"):
        key = required(route, "route_id")
        if key in index:
            raise ValueError("duplicate route ID")
        index[key] = {"route_id": key, "number": required(route, "route_short_name"),
                      "name": required(route, "route_long_name")}
    return index


def notice(entity, routes, stamp):
    alert = entity["alert"]
    if entity.get("is_deleted"):
        raise ValueError("deleted record in full alert feed")
    periods = []
    for period in items(alert["active_period"], "periods"):
        start, end = period["start"], period["end"]
        window = {"start": local(start), "end": local(end)}
        if end <= start:
            raise ValueError("invalid alert interval")
        window["phase"] = "upcoming" if stamp < start else "ended" if stamp >= end else "active"
        periods.append(window)
    affected = {}
    for target in items(alert["informed_entity"], "affected services"):
        key = required(target, "route_id")
        if key not in routes:
            raise ValueError(f"unknown affected route ID {key}")
        if "trip" in target:
            trip = target["trip"]
            required(trip, "trip_id")
            if trip.get("route_id", key) != key:
                raise ValueError("inconsistent trip route")
        if "stop_id" in target:
            required(target, "stop_id")
        affected[key] = routes[key]
    updated = entity["last_updated_timestamp"]
    row = {"id": required(entity, "id"), "headline": english(alert, "header_text"),
           "description": english(alert, "description_text"), "effect": required(alert, "effect"),
           "cause": required(alert, "cause"), "severity": required(alert, "severity_level"),
           "last_updated": local(updated), "periods": periods, "routes": list(affected.values()),
           "informed_entity": alert["informed_entity"]}
    if updated > stamp:
        raise ValueError("alert modification after snapshot")
    return row


def parse(feed, routes, now, number=None, route_id=None, period="open"):
    if not isinstance(feed, dict) or set(feed) != {"header", "entity"}:
        raise ValueError("unexpected or paginated service alert response")
    header = feed["header"]
    stamp = header["timestamp"]
    latest = local(stamp)
    if header["incrementality"] != 0 or stamp > now + 60:
        raise ValueError("expected a full Baybus feed without future timestamp")
    index = route_index(routes)
    selected = {k: v for k, v in index.items()
                if (number is None or v["number"].casefold() == number.strip().casefold())
                and (route_id is None or k == route_id.strip())}
    if not selected:
        raise InputError("route not found in the Baybus directory")
    records = items(feed["entity"], "service alerts")
    seen = set()
    rows = []
    for entity in records:
        row = notice(entity, index, stamp)
        if row["id"] in seen:
            raise ValueError("duplicate alert ID")
        seen.add(row["id"])
        phases = {p["phase"] for p in row["periods"]}
        if period == "open" and phases == {"ended"}:
            continue
        if period in ("active", "upcoming") and period not in phases:
            continue
        if any(r["route_id"] in selected for r in row["routes"]):
            rows.append(row)
    meta = provenance(FEED, PUBLISHER, licence=LICENCE, latest_data=latest)
    warnings = ["Periods are relative to the feed time. Missing alerts do not confirm normal service."]
    if now - stamp > 900:
        warnings.insert(0, "Snapshot over 15 minutes old. Current service conditions unknown.")
    if number is not None and len(selected) > 1:
        warnings.append("Shared route number. Check the route name and ID for each service.")
    if not rows:
        warnings.append("No matching notices in this snapshot. Service status unknown.")
    meta.update(alerts_page=SOURCE_URL, routes_url=ROUTES, time_zone="Pacific/Auckland", total_alerts=len(records),
                matches=len(rows), paging_complete=True, warnings=warnings)
    if number is not None or route_id is not None:
        meta["matched_routes"] = list(selected.values())
    return result_envelope(rows, meta)


def display(data):
    meta = data["meta"]
    print(f"{LICENCE}\nFeed {meta['latest_data']} (Pacific/Auckland), retrieved {meta['retrieved_at']}")
    print(f"{meta['matches']} matching notices of {meta['total_alerts']} published")
    print(*meta["warnings"], sep="\n")
    for route in meta.get("matched_routes", []):
        print(f"Matched {route['number']} ({route['route_id']}) {route['name']}")
    for row in data["results"]:
        print(f"\n{row['id']} | {row['headline']} | {row['effect']}")
        for p in row["periods"]:
            print(f"{p['phase']} {p['start']} to {p['end']}")
        for r in row["routes"]:
            print(f"{r['number']} ({r['route_id']}) {r['name']}")
        print(row["description"])
    print(FEED, ROUTES, sep="\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Published Baybus service alerts")
    alerts = parser.add_subparsers(dest="command", required=True).add_parser("alerts")
    routes = alerts.add_mutually_exclusive_group()
    routes.add_argument("--route", help="exact public number, including any letter")
    routes.add_argument("--route-id", help="exact Baybus route ID")
    alerts.add_argument("--period", choices=("open", "active", "upcoming", "all"), default="open")
    alerts.add_argument("--json", action="store_true")
    url = FEED
    try:
        args = parser.parse_args(argv)
        options = {"allowed_hosts": {"www.baybus.co.nz"}, "timeout": 10}
        feed = nzfetch.fetch_json(url, **options)
        url = ROUTES
        directory = nzfetch.fetch_json(url, **options)
        url = FEED
        data = parse(feed, directory, time.time(), args.route, args.route_id, args.period)
    except (nzfetch.FetchError, ValueError, KeyError, TypeError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if isinstance(exc, nzfetch.UnexpectedReply) or str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        message = f"Invalid Baybus feed or routes: {exc}" if code == 6 else str(exc)
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{message} ({url})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
