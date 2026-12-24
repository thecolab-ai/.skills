#!/usr/bin/env python3
"""Read one public Gold Coast or Townsville airport flight snapshot."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "web-data.qldairports.com.au"
AIRPORTS = {
    "OOL": ("Gold Coast Airport", "YBCG", "gcal"),
    "TSV": ("Townsville Airport", "YBTL", "tsv"),
}
DIRECTIONS = {"A": "arrivals", "D": "departures"}
AEST = timezone(timedelta(hours=10))
RIGHTS = "Airport website terms restrict reproduction and commercial use. Personal use only."
NOTICE = ("Public snapshot only. All times AEST (UTC+10). Empty public status messages mean "
          "unknown here. The website can apply its own status labels. Confirm with the airline.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def url_for(code):
    return f"https://{HOST}/{AIRPORTS[code][2]}/data/QALFlights.xml"


def field(node, name):
    hits = node.findall(name)
    if len(hits) > 1 or (hits and len(hits[0])):
        raise ValueError(f"Ambiguous {name}")
    return ((hits[0].text or "").strip() or None) if hits else None


def stamp(value):
    if not value or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", value):
        raise ValueError("Missing or changed Queensland time")
    return datetime.fromisoformat(value).replace(tzinfo=AEST)


def flight_number(value):
    code = "".join((value or "").upper().split())
    if not re.fullmatch(r"[A-Z0-9]{2,3}[0-9]{1,5}[A-Z]?", code):
        raise ValueError("Expected a complete flight number")
    return code


def public_row(node, airport):
    direction = DIRECTIONS.get(field(node, "vector"))
    number = flight_number(field(node, "flightNumber"))
    name, port = field(node, "portName"), field(node, "portIATA")
    if not direction or not name or not re.fullmatch("[A-Z]{3}", port or ""):
        raise ValueError("Missing direction or port")
    scheduled = stamp(field(node, "scheduled"))
    estimate = field(node, "estimated")
    shares = node.findall("codeShares")
    if len(shares) > 1 or any(c.tag != "codeShare" for block in shares for c in block):
        raise ValueError("Unrecognised codeshare list")
    codes = [flight_number(c.text) for c in node.findall("codeShares/codeShare")]
    gate = field(node, "gate") if direction == "departures" else None
    if airport == "OOL" and gate and re.fullmatch(r"Int'?l|3[0-9]|40", gate, re.I):
        gate = "International"
    return dict(direction=direction, flight=number, codeshares=codes, port=name, port_iata=port,
                scheduled=scheduled.isoformat(), estimated=stamp(estimate).isoformat() if estimate else None,
                public_message=field(node, "statusMsgPublic"), gate=gate,
                reclaim=field(node, "carousel") if direction == "arrivals" else None)


def parse(raw, airport, now):
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("Unexpected XML declarations")
    root = ET.fromstring(raw)
    if root.tag != "flights" or set(root.attrib) != {"TimeStamp"}:
        raise ValueError("Missing, paged or changed flight board")
    updated = stamp(root.attrib["TimeStamp"])
    if now - updated < -timedelta(minutes=1):
        raise ValueError("Future flight board")
    rows, skipped, seen = [], [], set()
    for node in root:
        if node.tag != "flight":
            raise ValueError("Unexpected flight board structure")
        public = field(node, "public")
        if public == "N":
            continue
        if public != "Y":
            raise ValueError("Unverified publication flag")
        if field(node, "homeAirport") != AIRPORTS[airport][1]:
            raise ValueError("Unverified airport")
        position = len(rows) + len(skipped) + 1
        try:
            row = public_row(node, airport)
            key = (row["direction"], row["flight"], row["scheduled"], row["port_iata"])
            if key in seen:
                raise ValueError("Duplicate flight listing")
            seen.add(key)
            rows.append(row)
        except ValueError as exc:
            skipped.append(dict(public_position=position, flight=node.findtext("flightNumber"),
                                reason=str(exc)))
    if skipped and not rows:
        raise ValueError("No verifiable public flights in snapshot")
    return rows, skipped, updated


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--airport", required=True, type=str.upper, choices=AIRPORTS)
    parser.add_argument("--direction", choices=DIRECTIONS.values())
    parser.add_argument("--flight", help="Exact operating flight number or codeshare")
    parser.add_argument("--json", action="store_true")
    meta = provenance(url_for("OOL"), "Queensland Airports Limited", licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        url = url_for(args.airport)
        owner = AIRPORTS[args.airport][0]
        meta = provenance(url, owner, licence=RIGHTS)
        number = flight_number(args.flight) if args.flight is not None else None
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], max_bytes=1_000_000, timeout=15, same_page=True)
        if final != url:
            raise ValueError("Unexpected flight board redirect")
        now = datetime.now(timezone.utc)
        rows, skipped, updated = parse(raw, args.airport, now)
        matches = [r for r in rows if (not args.direction or r["direction"] == args.direction)
                   and (not number or number == r["flight"] or number in r["codeshares"])]
        meta = provenance(url, owner, licence=RIGHTS, latest_data=updated.isoformat(), retrieved_at=now.isoformat())
        meta.update(airport=args.airport, timezone="Australia/Brisbane", warning=NOTICE, total=len(rows)+len(skipped),
                    returned=len(matches), paging_complete=True, partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped))
        if now - updated > timedelta(minutes=10):
            meta["warning"] += " This board is over ten minutes old. Flight information may have changed."
        if not rows:
            meta["warning"] += " No public flights listed. Non-public flights and current flight status are unknown."
        elif not matches:
            if skipped:
                raise ValueError("No verifiable match in partial snapshot")
            raise Invalid("No matching flight in the published snapshot. Flight status unknown.")
        return result_envelope(matches, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Flight board unavailable: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, LookupError) as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["publisher"], m["source_url"], "retrieved", m["retrieved_at"])
        print(f"{m['returned']} of {m['total']} public listings at {m['latest_data']}.", m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["flight"], row["direction"], row["port"], row["port_iata"],
                  "scheduled", row["scheduled"], "estimated", row["estimated"] or "unknown",
                  "| message", row["public_message"] or "unknown")
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
            if row["direction"] == "arrivals":
                print("  Reclaim", row["reclaim"] or "unknown")
            else:
                print("  Gate", row["gate"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
