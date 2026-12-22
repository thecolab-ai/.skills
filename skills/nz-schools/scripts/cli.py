#!/usr/bin/env python3
"""Query the official nightly Ministry of Education Schools Directory API."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import enrolment_zones  # noqa: E402
import nzfetch  # noqa: E402
from result_contract import result_envelope, utc_now  # noqa: E402
from schools_directory import DATA_URL, RESOURCE_URL, nearest, normalize, opened_since  # noqa: E402

HOSTS = {"catalogue.data.govt.nz"}
MAX_DATASTORE_PAGES = 10
WARNINGS = [
    "Directory fields, including the Equity Index, are not school rankings or quality claims.",
    "Indicative rolls are ENROL estimates rather than formal roll-return counts.",
    "Enrolment schemes and school details can change; confirm with the school or Ministry.",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, positional in (("search", "query"), ("school", "id"), ("region", "name")):
        child = commands.add_parser(command)
        child.add_argument(positional)
        child.add_argument("--limit", type=int, default=20)
        child.add_argument("--json", action="store_true")
    near = commands.add_parser("near")
    near.add_argument("--lat", type=float, required=True)
    near.add_argument("--lon", type=float, required=True)
    near.add_argument("--limit", type=int, default=20)
    near.add_argument("--json", action="store_true")
    zone = commands.add_parser("zone", help="mapped enrolment zones at a point, or for one school")
    zone.add_argument("--lat", type=float, help="WGS84 latitude; use with --lon")
    zone.add_argument("--lon", type=float, help="WGS84 longitude; use with --lat")
    zone.add_argument("--school", metavar="ID", help="Ministry school number: says whether it has a mapped zone")
    zone.add_argument("--address", help="not supported: look up the coordinates first")
    zone.add_argument("--limit", type=int, default=20)
    zone.add_argument("--json", action="store_true")
    changes = commands.add_parser("changes")
    changes.add_argument("--since", required=True)
    changes.add_argument("--limit", type=int, default=20)
    changes.add_argument("--json", action="store_true")
    return parser


def parse_input_date(value: str, option: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date")
    return parsed


def _ckan_result(response: object, label: str) -> dict:
    if not isinstance(response, dict):
        raise ValueError(f"{label} response must be a JSON object")
    if response.get("success") is False:
        raise ValueError(f"{label} reported success=false")
    result = response.get("result")
    if not isinstance(result, dict):
        raise ValueError(f"{label} result must be a JSON object")
    return result


def _fetch_all_records() -> list:
    all_records: list = []
    offset = 0
    total: int | None = None
    for _ in range(MAX_DATASTORE_PAGES):
        url = DATA_URL if offset == 0 else f"{DATA_URL}&offset={offset}"
        payload = _ckan_result(nzfetch.fetch_json(url, timeout=30, allowed_hosts=HOSTS), "Schools Directory datastore")
        batch = payload.get("records")
        if not isinstance(batch, list):
            raise ValueError("Schools Directory datastore records must be a list")
        raw_total = payload.get("total")
        if raw_total is not None:
            if isinstance(raw_total, bool) or not isinstance(raw_total, int) or raw_total < 0:
                raise ValueError("Schools Directory datastore total must be a non-negative integer")
            total = raw_total
        all_records.extend(batch)
        if total is None or len(all_records) >= total:
            return all_records
        if not batch:
            raise ValueError(f"Schools Directory datastore truncated at {len(all_records)} of {total} records")
        offset = len(all_records)
    raise ValueError(f"Schools Directory datastore exceeded pagination limit ({len(all_records)} of {total} records)")


def zone_answer(args: argparse.Namespace) -> dict:
    """Zones at a point, one school's zones, or whether one school's zone covers a point."""
    today = enrolment_zones.nz_today()
    body, source_url, retrieved_at = enrolment_zones.fetch_zip()
    zone_file = enrolment_zones.ZoneFile(body)
    warnings = list(enrolment_zones.WARNINGS)
    has_point = args.lat is not None
    inside, close = zone_file.at(args.lat, args.lon, today) if has_point else ([], [])

    if args.school is None:
        found = inside
        if len(inside) > 1:
            warnings.append(f"{len(inside)} mapped zones cover this point. Zones overlap, so an address can be in several at once.")
        elif not inside:
            warnings.append(
                "No mapped zone covers this point. That doesn't show the address is out of zone: some schemes have no map, "
                "and schools without an enrolment scheme have no zone at all."
            )
        warnings.append(
            "Only schools with a mapped zone can appear here. Check any other school with zone --school ID."
        )
        for zone in close:
            warnings.append(
                f"The point is {zone['metres_to_boundary']} m outside the mapped {zone['zone_name']} zone, too close to call from this map."
            )
        for zone in inside:
            if zone["near_boundary"]:
                warnings.append(
                    f"The point is only {zone['metres_to_boundary']} m inside the {zone['zone_name']} zone, too close to call from this map."
                )
        data = found[: args.limit]
        if len(data) < len(found):
            warnings.append(f"Partial: showing {len(data)} of {len(found)} zones. Raise --limit.")
    else:
        zones = zone_file.for_school(args.school, today)
        found = zones
        record, directory_note = school_directory_record(args.school, retrieved_at)
        if zones:
            status = "mapped_zone"
        elif record is None and directory_note is None:
            raise LookupError(f"no school with Ministry number '{args.school}' in the directory or the zone file")
        elif record is None:
            status = "unknown"
        elif record["enrolment_scheme"] == "Yes":
            status = "scheme_without_mapped_zone"
            warnings.append("The directory says this school has an enrolment scheme, but the zone file has no map for it. Ask the school.")
        elif record["enrolment_scheme"] == "No":
            status = "no_enrolment_scheme"
            warnings.append("The directory says this school has no enrolment scheme, so it has no zone.")
        else:
            status = "unknown"
        if directory_note:
            warnings.append(directory_note)
        if zones and record and record["enrolment_scheme"] == "No":
            warnings.append("The zone file maps a zone for this school, but the directory says it has no enrolment scheme. Ask the school.")
        row = {
            "school_id": args.school,
            "name": record["name"] if record else (zones[0]["zone_name"] if zones else None),
            "zone_status": status,
            "directory_enrolment_scheme": record["enrolment_scheme"] if record else None,
            "zones": zones,
        }
        if has_point:
            covering = {zone["zone_id"] for zone in inside}
            for zone in zones:
                zone["contains_point"] = zone["zone_id"] in covering
            row["point_in_mapped_zone"] = any(zone["contains_point"] for zone in zones) if zones else None
            for zone in (*inside, *close):
                if zone["school_id"] == args.school and zone["near_boundary"]:
                    warnings.append(f"The point is within {enrolment_zones.NEAR_BOUNDARY_M} m of the edge of the {zone['zone_name']} zone, too close to call from this map.")
        data = [row]
    warnings += enrolment_zones.date_warnings(found, zone_file.version, today)
    envelope = result_envelope(
        ok=True,
        source_name=enrolment_zones.PUBLISHER,
        source_url=source_url,
        retrieved_at=retrieved_at,
        freshness=f"zone file version {zone_file.version or 'not stated'}",
        query={key: value for key, value in vars(args).items() if value is not None},
        data=data,
        warnings=warnings,
        blocked=False,
    )
    envelope["source"].update(licence=enrolment_zones.LICENCE, page=enrolment_zones.PAGE_URL, latest_data=zone_file.version)
    return envelope


def school_directory_record(school_id: str, retrieved_at: str) -> tuple[dict | None, str | None]:
    """(directory record or None, why the directory could not be read or None)."""
    try:
        rows = _fetch_all_records()
    except (nzfetch.FetchError, ValueError) as exc:
        return None, f"The Schools Directory could not be read, so its enrolment scheme status is unknown: {exc}"
    for row in rows:
        record = normalize(row, source_url=DATA_URL, retrieved_at=retrieved_at, last_modified=None)
        if record["school_id"] == school_id:
            return record, None
    return None, None


def print_zones(envelope: dict) -> None:
    for row in envelope["data"]:
        zones = row.get("zones", [row])
        if "zones" in row:
            print(f"[{row['school_id']}] {row['name'] or 'Unknown'} | {row['zone_status'].replace('_', ' ')}")
        for zone in zones:
            starts = f"applies from {zone['effective_date']}" if zone["effective_date"] else "start date not given"
            parts = [f"[{zone['school_id']}] {zone['zone_name']}", zone["school_type"] or "type not given", starts]
            if "contains_point" in zone:
                parts.append("covers the point" if zone["contains_point"] else "doesn't cover the point")
            print(" | ".join(parts))
    for warning in envelope["warnings"]:
        print(f"Note: {warning}")
    source = envelope["source"]
    print(f"Source: {source['url']} ({source['freshness']}; retrieved {source['retrieved_at']})")


def print_human(data: list[dict], source_url: str, last_modified: str | None) -> None:
    if not data:
        print("No matching schools found.")
        return
    for row in data:
        parts = [f"[{row.get('school_id') or '?'}] {row.get('name') or 'Unknown'}"]
        if row.get("school_type"):
            parts.append(str(row["school_type"]))
        if row.get("town_city"):
            parts.append(str(row["town_city"]))
        if row.get("total_roll") is not None:
            parts.append(f"roll {row['total_roll']}")
        if row.get("distance_km") is not None:
            parts.append(f"{row['distance_km']:.3f} km")
        if row.get("change_type") and row.get("date_opened"):
            parts.append(f"opened {str(row['date_opened'])[:10]}")
        print(" | ".join(parts))
    print(f"Source: {source_url} (last modified {last_modified or 'unknown'})")


def main() -> int:
    args = build_parser().parse_args()
    if not 1 <= args.limit <= 100:
        print(json.dumps({"error": "invalid_input", "message": "--limit must be between 1 and 100"}), file=sys.stderr)
        return 2
    if args.command == "zone" and args.address:
        print(
            json.dumps(
                {
                    "error": "unsupported_operation",
                    "message": "zone does not look up addresses. Find the address's coordinates with an address lookup skill, then use zone --lat --lon.",
                }
            ),
            file=sys.stderr,
        )
        return 7
    try:
        if args.command == "zone":
            if (args.lat is None) != (args.lon is None):
                raise LookupError("use --lat and --lon together")
            if args.lat is None and args.school is None:
                raise LookupError("zone needs --lat and --lon, or --school ID")
            if args.school is not None and not args.school.isdigit():
                raise LookupError("--school must be a Ministry school number")
            # Written so NaN fails too. The Chatham Islands are at about 176 degrees west.
            if args.lat is not None and not (-53 <= args.lat <= -29 and (160 <= args.lon <= 180 or -180 <= args.lon <= -175)):
                raise LookupError("the point is outside New Zealand; check that latitude and longitude aren't swapped")
        if args.command == "near" and (
            not math.isfinite(args.lat)
            or not math.isfinite(args.lon)
            or not -90 <= args.lat <= 90
            or not -180 <= args.lon <= 180
        ):
            raise LookupError("latitude must be between -90 and 90 and longitude between -180 and 180")
        since = parse_input_date(args.since, "--since") if args.command == "changes" else None
    except LookupError as exc:
        print(json.dumps({"error": "invalid_input", "message": str(exc)}), file=sys.stderr)
        return 2
    retrieved_at = utc_now()
    try:
        if args.command == "zone":
            envelope = zone_answer(args)
            if args.json:
                print(json.dumps(envelope, indent=2, ensure_ascii=False, allow_nan=False))
            else:
                print_zones(envelope)
            return 0
        metadata = _ckan_result(nzfetch.fetch_json(RESOURCE_URL, timeout=25, allowed_hosts=HOSTS), "Schools Directory metadata")
        raw_records = _fetch_all_records()
        source_url = metadata.get("url") or DATA_URL
        records = [
            normalize(row, source_url=source_url, retrieved_at=retrieved_at, last_modified=metadata.get("last_modified"))
            for row in raw_records
        ]
        if args.command == "search":
            needle = args.query.casefold()
            fields = ("school_id", "name", "school_type", "authority", "address_text", "town_city", "territorial_authority", "regional_council", "education_region", "year_levels")
            data = [row for row in records if any(needle in str(row.get(field) or "").casefold() for field in fields)][: args.limit]
        elif args.command == "school":
            data = [row for row in records if row["school_id"] == str(args.id)][: args.limit]
        elif args.command == "region":
            needle = args.name.casefold()
            data = [
                row
                for row in records
                if any(needle in str(row.get(field) or "").casefold() for field in ("regional_council", "education_region", "territorial_authority"))
            ][: args.limit]
        elif args.command == "near":
            data = nearest(records, args.lat, args.lon, args.limit)
        else:
            data = opened_since(records, since, args.limit)
        warnings = list(WARNINGS)
        if args.command == "changes":
            warnings.append("Changes covers opening dates present in the current directory; it does not claim to enumerate closures, mergers or renames.")
        envelope = result_envelope(
            ok=True,
            source_name="Ministry of Education Schools Directory",
            source_url=source_url,
            retrieved_at=retrieved_at,
            freshness=f"nightly; resource last modified {metadata.get('last_modified')}",
            query=vars(args),
            data=data,
            warnings=warnings,
            blocked=False,
        )
        if args.json:
            print(json.dumps(envelope, indent=2, ensure_ascii=False, allow_nan=False))
        else:
            print_human(data, source_url, metadata.get("last_modified"))
        return 0
    except LookupError as exc:
        # KeyError and IndexError are LookupErrors too, but mean a changed source.
        invalid = type(exc) is LookupError
        error = "invalid_input" if invalid else "source_schema_failure"
        print(json.dumps({"error": error, "message": str(exc)}), file=sys.stderr)
        return 2 if invalid else 6
    except ValueError as exc:
        print(json.dumps({"error": "source_schema_failure", "message": str(exc)}), file=sys.stderr)
        return 6
    except nzfetch.RateLimited as exc:
        print(json.dumps({"error": "rate_limited", "message": str(exc), "retry_after": exc.retry_after}), file=sys.stderr)
        return 4
    except nzfetch.Blocked as exc:
        print(json.dumps({"error": "blocked", "message": str(exc)}), file=sys.stderr)
        return 4
    except nzfetch.UnexpectedReply as exc:
        print(json.dumps({"error": "source_schema_failure", "message": str(exc)}), file=sys.stderr)
        return 6
    except nzfetch.FetchError as exc:
        print(json.dumps({"error": "source_unavailable", "message": str(exc)}), file=sys.stderr)
        return 5
    except TypeError as exc:
        print(json.dumps({"error": "source_schema_failure", "message": str(exc)}), file=sys.stderr)
        return 6


if __name__ == "__main__":
    raise SystemExit(main())
