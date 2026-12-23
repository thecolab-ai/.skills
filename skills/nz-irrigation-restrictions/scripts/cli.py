#!/usr/bin/env python3
"""Look up what a council publishes about irrigation restrictions at a named control site."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

import sources
from provenance import error_envelope, provenance, result_envelope

nzfetch = sources.nzfetch
SUGGESTION = "Nearest sites are only a suggestion. Use the control site named on the consent, which may be on another river."


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise sources.BadRequest(message)


def meta_for(council: str | None, latest: str | None = None) -> dict:
    if council not in sources.COUNCILS:
        return provenance(sources.COUNCILS["canterbury"]["source_url"], "Regional councils (each result names its own)")
    info = sources.COUNCILS[council]
    return provenance(info["source_url"], info["publisher"], licence=info["licence"], latest_data=latest)


def council_name(value: str) -> str:
    key = value.strip().lower().replace("'", "").replace(" ", "-")
    key = {"ecan": "canterbury", "gwrc": "wellington", "greater-wellington": "wellington", "hbrc": "hawkes-bay",
           "manawatu-whanganui": "horizons", "gdc": "gisborne"}.get(key, key)
    if key in sources.COUNCILS or key in sources.NOT_COVERED:
        return key
    raise sources.BadRequest(f"unknown council '{value}'. Choose from: {', '.join(sources.COUNCILS)}")


def limit(value: str) -> int:
    count = int(value)
    if not 1 <= count <= 500:
        raise argparse.ArgumentTypeError("must be from 1 to 500")
    return count


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    status = commands.add_parser("status", help="what the council publishes for one control site")
    status.add_argument("--council", required=True)
    status.add_argument("--site", required=True, help="control site name or number, as written on the consent")
    status.add_argument("--band", help="band, block, trigger flow or take type; omit to list them all")
    sites = commands.add_parser("sites", help="control sites a council publishes")
    sites.add_argument("--council", required=True)
    sites.add_argument("--search", help="only names containing these words")
    sites.add_argument("--limit", type=limit, default=50)
    near = commands.add_parser("near", help="control sites nearest a point (a suggestion only)")
    near.add_argument("--council", required=True)
    near.add_argument("--lat", type=float, required=True)
    near.add_argument("--lon", type=float, required=True)
    near.add_argument("--limit", type=limit, default=5)
    coverage = commands.add_parser("coverage", help="councils covered, and why others are not")
    for command in (status, sites, near, coverage):
        command.add_argument("--json", action="store_true", help="print JSON")
    return parser


def run(args, now: datetime) -> dict:
    if args.command == "coverage":
        rows = [{"council": k, "covered": True, "publishes": v["publishes"], "source_url": v["source_url"], "licence": v["licence"], "council_contact": v["contact"]} for k, v in sources.COUNCILS.items()]
        rows += [{"council": k, "covered": False, "reason": v} for k, v in sources.NOT_COVERED.items()]
        return result_envelope(rows, meta_for(None))

    council = args.council
    if args.command == "status":
        results, exact = sources.STATUS[council](args.site, args.band, now)
        for item in results:
            if not exact:
                item["warnings"].insert(0, f"'{args.site}' was matched to '{item['site']}'. Check that this is the site named on the consent.")
        times = [r["reading"]["time"] for r in results if r["reading"]]
        meta = meta_for(council, max(times) if times else None)
        meta["source_url"] = results[0]["source_url"]
        return result_envelope(results, meta)

    if args.command == "sites":
        found = sources.list_sites(council)
        if args.search:
            words = set(sources.tokens(args.search))
            found = [s for s in found if words and words <= set(sources.tokens(s["name"]))]
        rows = [{"council": council, "site": s["name"], "site_id": s.get("id")} for s in found]
    else:
        if not (-48 <= args.lat <= -34 and 166 <= args.lon <= 179):
            raise sources.BadRequest("--lat and --lon must be a point in mainland New Zealand, for example --lat -43.75 --lon 171.75")
        placed = sources.list_sites_with_points(council)
        rows = sorted(
            ({"council": council, "site": s["name"], "site_id": s.get("id"), "distance_km": round(sources.distance_km(args.lat, args.lon, s["lat"], s["lon"]), 1), "note": SUGGESTION}
             for s in placed if s.get("lat") is not None and s.get("lon") is not None),
            key=lambda r: r["distance_km"],
        )
        if not rows:
            raise sources.SourceChanged("no published control site could be placed on the map")
    meta = meta_for(council)
    meta["source_url"] = sources.COUNCILS[council].get("sites_url", meta["source_url"])
    meta["total_matches"], meta["returned"] = len(rows), min(len(rows), args.limit)
    if args.command == "near":
        meta["warning"] = SUGGESTION
        meta["sites_without_coordinates"] = len(placed) - len(rows)
    return result_envelope(rows[: args.limit], meta)


STATUS_TEXT = {
    sources.NOT_RESTRICTED: "Not restricted at this site and band (council's status)",
    sources.NEARING: "Nearing restriction levels, not in restriction (council's status)",
    sources.PARTLY: "Partly restricted (council's status)",
    sources.RESTRICTED: "RESTRICTED (council's status)",
    sources.NOT_DECLARED: "Not stated. The council publishes cut-offs and flow, not a status",
    sources.UNKNOWN: "UNKNOWN",
}


def print_status(item: dict) -> None:
    print(f"\n{item['site']}" + (f" [{item['site_id']}]" if item["site_id"] else "") + f", {item['council']}")
    print(f"  Band: {item['band'] or 'none published'}")
    print(f"  Status: {STATUS_TEXT[item['status']]}")
    for reason in item["unknown_reasons"]:
        print(f"    Why unknown: {reason}")
    published = item["council_published"]
    if published:
        shown = "; ".join(f"{k.replace('_l_s', ' (l/s)').replace('_', ' ')}: {v}" for k, v in published.items() if v is not None)
        print(f"  Council published: {shown}")
    trigger = item["trigger"]
    if isinstance(trigger, list):
        for rule in trigger:
            flow = rule.get("applies_when_flow_is_below_l_s", rule.get("applies_when_flow_is_at_or_below_l_s"))
            word = "below" if "applies_when_flow_is_below_l_s" in rule else "at or below"
            print(f"  Cut-off: {rule['rule']} when flow is {word} {flow:g} l/s ({rule['applies_to']})")
    elif trigger:
        print(f"  Trigger: {trigger['value']:g} {trigger['unit']}")
    else:
        print("  Trigger: not available")
    if item["trigger_note"]:
        print(f"    {item['trigger_note']}")
    reading = item["reading"]
    if reading:
        print(f"  Reading: {reading['kind'].replace('_', ' ')} {reading['value']:g} {reading['unit']} at {reading['time']}")
        for key in ("time_note", "unit_basis"):
            if reading.get(key):
                print(f"    {reading[key]}")
    else:
        print("  Reading: none")
    day = item.get("previous_day_flow")
    if day:
        state = "complete" if day["complete"] else "INCOMPLETE"
        print(f"  Previous day {day['date']} (NZST): mean {day['mean_l_s']} l/s, median {day['median_l_s']} l/s, record {state}")
    if item.get("next_day"):
        print(f"  Tomorrow ({item['next_day']['restriction_date']}): {item['next_day']['allocation_percent']:g}% of allocation. Not today's status.")
    for warning in item["warnings"]:
        print(f"  Warning: {warning}")
    print(f"  Source: {item['source_url']}")
    print(f"  Check with the council: {item['council_contact']['phone']}, {item['council_contact']['url']}")
    for line in item["not_checked"]:
        print(f"  Not checked: {line}")


def print_text(command: str, envelope: dict) -> None:
    meta, rows = envelope["meta"], envelope["results"]
    if command == "status":
        print(f"{meta['publisher']}, retrieved {meta['retrieved_at']}")
        for item in rows:
            print_status(item)
        if meta.get("licence"):
            print(f"\nTerms: {meta['licence']}")
        return
    if command == "coverage":
        for row in rows:
            print(f"{row['council']}: " + (row["publishes"] if row["covered"] else f"not covered. {row['reason']}"))
        return
    for row in rows:
        extra = f"  {row['distance_km']} km" if "distance_km" in row else ""
        print(row["site"] + (f" [{row['site_id']}]" if row["site_id"] else "") + extra)
    print(f"\nShowing {meta['returned']} of {meta['total_matches']}. Source: {meta['source_url']}, retrieved {meta['retrieved_at']}")
    if command == "near":
        if meta["sites_without_coordinates"]:
            print(f"{meta['sites_without_coordinates']} more sites have no published position, so a closer one may be missing.")
        print(SUGGESTION)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    as_json, council, command = "--json" in argv, None, None
    try:
        args = build_parser().parse_args(argv)
        command = args.command
        if command != "coverage":
            council = args.council = council_name(args.council)
            if council in sources.NOT_COVERED:
                return fail(7, f"{council} is not covered. {sources.NOT_COVERED[council]}", council, command, as_json)
        envelope = run(args, datetime.now(timezone.utc))
    except sources.BadRequest as exc:
        return fail(2, str(exc), council, command, as_json)
    except nzfetch.RateLimited as exc:
        return fail(4, f"network error: the council's server is rate limiting requests: {exc}", council, command, as_json, exc.retry_after)
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: the council's server refused this network: {exc}", council, command, as_json)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", council, command, as_json)
    except sources.SourceChanged as exc:
        return fail(6, f"the council's data is not in the reviewed format: {exc}", council, command, as_json)
    if as_json:
        print(json.dumps(envelope, indent=2, ensure_ascii=False))
    else:
        print_text(command, envelope)
    return 0


def fail(code: int, message: str, council: str | None, command: str | None, as_json: bool, retry_after: str | None = None) -> int:
    envelope = error_envelope(code, message, meta_for(council), retry_after=retry_after)
    if command == "status":
        envelope["error"]["status"] = sources.UNKNOWN
        envelope["error"]["council_contact"] = sources.COUNCILS.get(council, {}).get("contact")
    if as_json:
        print(json.dumps(envelope, indent=2, ensure_ascii=False))
        return code
    if command == "status":
        print("Status: UNKNOWN", file=sys.stderr)
    print(f"Error: {message}", file=sys.stderr)
    if command == "status" and council in sources.COUNCILS:
        contact = sources.COUNCILS[council]["contact"]
        print(f"Check with the council: {contact['phone']}, {contact['url']}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
