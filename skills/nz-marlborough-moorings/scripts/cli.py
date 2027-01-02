#!/usr/bin/env python3
"""Mooring consents on Marlborough District Council's register."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import math
import re
import sys

from kit import Changed, InputError, Parser, run
from mdcgis import LICENCE, PUBLISHER, ROOT, inside, place, quote, read
import nztime
from provenance import add_spatial_arguments

LAYER = f"{ROOT}/14"
# Applicant, vessel and property file fields are left out on purpose: they can identify people.
MEASURES = {"WaterDepthAtMHW": "depth_at_mean_high_water_m", "WaterDepthAtMLWS": "depth_at_mean_low_water_springs_m", "VesselLength": "vessel_length_m",
            "LengthOfTackle": "tackle_length_m", "SwingCircleRadius": "swing_circle_radius_m", "WeightOfMooringBlock": "block_weight_kg"}
FIELDS = ["MooringNo", "ConsentNumber", "DecisionMadeDescription", "ConsentStatusDescription", "ExpiryDate", "IsSternTieMooring", "ClubMooring", *MEASURES]
STATUSES = ("active", "surrendered", "expired", "lapsed", "cancelled", "transferred", "none")
FRESHNESS = "The council says this layer is rebuilt overnight. It gives no date for the data or for any record."


def text(value):
    return " ".join(value.split()) or None if isinstance(value, str) else None


def flag(value, yes, no):
    return {yes: True, no: False}.get(text(value))


def record(feature):
    """(row, names of the values that could not be read)."""
    raw = feature["attributes"]
    data = dict.fromkeys(FIELDS) | raw
    odd = [field for field in FIELDS if field not in raw]
    for field in ("DecisionMadeDescription", "ConsentStatusDescription", "ConsentNumber"):
        if data[field] is not None and not isinstance(data[field], str):
            odd.append(field)
    lon, lat = place(feature)
    if lon is None:
        odd.append("position")
    expiry = data["ExpiryDate"]
    if expiry is not None:
        try:
            if type(expiry) not in (int, float):
                raise ValueError
            expiry = datetime.fromtimestamp(expiry / 1000, timezone.utc).astimezone(nztime.NZ).date().isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            expiry = None
            odd.append("expiry_date")
    row = {"mooring_number": text(data["MooringNo"]), "consent_number": text(data["ConsentNumber"]),
           "decision": text(data["DecisionMadeDescription"]), "consent_status": text(data["ConsentStatusDescription"]), "expiry_date": expiry}
    for field, name in MEASURES.items():
        value = data[field]
        good = value is None or isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 and math.isfinite(value)
        row[name] = (int(value) if value == int(value) else value) if good and value is not None else None
        if not good:
            odd.append(name)
    row |= {"stern_tie": flag(data["IsSternTieMooring"], "1", "0"), "club_mooring": flag(data["ClubMooring"], "Yes", "No"), "lon": lon, "lat": lat}
    for field, key in (("ClubMooring", "club_mooring"), ("IsSternTieMooring", "stern_tie")):
        if data[field] is not None and row[key] is None:
            odd.append(key)
    if row["mooring_number"] is None:
        odd.append("mooring_number")
    high, low = row["depth_at_mean_high_water_m"], row["depth_at_mean_low_water_springs_m"]
    if high is not None and low is not None and high < low:
        row["depth_note"] = "The register gives less water at high tide than at low tide, so at least one depth is wrong."
    return row, odd


def fetch(timeout, where="1=1"):
    """(rows in number order, meta that every answer needs)."""
    rows, incomplete = [], []
    for feature in read(LAYER, FIELDS, timeout, where):
        row, odd = record(feature)
        rows.append(row)
        if odd:
            incomplete.append({"mooring_number": row["mooring_number"], "unreadable": odd})
    rows.sort(key=lambda r: (int(r["mooring_number"]) if (r["mooring_number"] or "").isdecimal() else 10**9, r["mooring_number"] or ""))
    warnings = [f"PARTIAL: {len(incomplete)} records have values that could not be read; see meta.incomplete"] if incomplete else []
    return rows, {"partial": bool(incomplete), "incomplete": incomplete, "data_date": None, "data_date_note": FRESHNESS, "warnings": warnings}


def lookup(args):
    numbers, consents = [], []
    for given in args.number:
        found = re.fullmatch(r"(?:mooring\s*)?(?:no\.?\s*|#\s*)?0*(\d{1,10})", given.strip(), re.I)
        if not found:
            raise InputError(f"{given!r} is not a mooring number: use digits, such as 1669")
        numbers.append(found[1])
    for given in args.consent:
        found = given.strip().upper()
        if not re.fullmatch(r"(?:MLB|U)?\d{6}(?:\.\d{1,2})?", found):
            raise InputError(f"{given!r} is not a consent number: use the form 071149.01 or 071149")
        consents.append(found)
    if not numbers and not consents:
        raise InputError("give a mooring number or --consent")
    rows, meta, missing = [], {}, []
    for where, name in [(f"MooringNo = {quote(n)}", f"mooring {n}") for n in dict.fromkeys(numbers)] + [
            (f"ConsentNumber = {quote(c)}" if "." in c else f"ConsentNumber LIKE {quote(c + '.%')}", f"consent {c}") for c in dict.fromkeys(consents)]:
        found, one = fetch(args.timeout, where)
        meta = {**one, "partial": one["partial"] or meta.get("partial", False), "incomplete": meta.get("incomplete", []) + one["incomplete"],
                "warnings": list(dict.fromkeys(meta.get("warnings", []) + one["warnings"]))}
        rows += [r for r in found if r not in rows]
        if not found:
            missing.append(name)
    if not rows:
        raise InputError(f"not on the register: {', '.join(missing)}. Check the number: this register covers Marlborough only")
    if missing:
        meta["warnings"].append(f"Not on the register: {', '.join(missing)}")
    return rows, {**meta, "not_found": missing, "matched": len(rows)}


def search(args):
    where = [f"ConsentStatusDescription = {quote(args.status.capitalize())}"] if args.status and args.status != "none" else []
    if args.club:
        where.append("ClubMooring = 'Yes'")
    if args.stern_tie:
        where.append("IsSternTieMooring = '1'")
    rows, meta = fetch(args.timeout, " AND ".join(where) or "1=1")
    if args.status == "none":
        rows = [r for r in rows if r["consent_status"] is None]
    if args.bbox:
        rows = [r for r in rows if inside(r, args.bbox)]
    meta["matched"], meta["truncated"] = len(rows), len(rows) > args.limit
    if meta["truncated"]:
        meta["partial"] = True
        meta["warnings"].append(f"PARTIAL: the first {args.limit} of {len(rows)} matches in number order. Raise --limit or narrow the search.")
    return rows[:args.limit], meta


def summary(args):
    rows, meta = fetch(args.timeout)
    if not rows:
        raise Changed("the mooring register is empty")
    counts = Counter((r["consent_status"], r["decision"]) for r in rows)
    return [{"consent_status": s, "decision": d, "records": n} for (s, d), n in counts.most_common()], {**meta, "records": len(rows)}


def show(payload):
    for row in payload["results"]:
        if "records" in row:
            print(f"{row['records']:>5}  {row['consent_status'] or '(no consent status)'}, decision {row['decision'] or 'not given'}")
            continue
        say = lambda name, unit: "not given" if row[name] is None else f"{row[name]} {unit}"
        print(f"Mooring {row['mooring_number'] or '(no number)'}: consent {row['consent_number'] or 'not given'}, "
              f"status {row['consent_status'] or 'not given'}, decision {row['decision'] or 'not given'}, expires {row['expiry_date'] or 'not given'}")
        print(f"  Depth {say('depth_at_mean_high_water_m', 'm')} at mean high water, {say('depth_at_mean_low_water_springs_m', 'm')} at mean low water springs")
        print(f"  Swing circle radius {say('swing_circle_radius_m', 'm')}, vessel length {say('vessel_length_m', 'm')}, "
              f"tackle {say('tackle_length_m', 'm')}, block {say('block_weight_kg', 'kg')}")
        print(f"  Position {row['lat']}, {row['lon']}; club mooring {row['club_mooring']}, stern tie {row['stern_tie']}")
        if "depth_note" in row:
            print(f"  {row['depth_note']}")
    if "matched" in payload["meta"]:
        print(f"{payload['meta']['matched']} records match.")
    print(payload["meta"]["data_date_note"])


def limit(value):
    number = int(value)
    if not 1 <= number <= 5000:
        raise ValueError
    return number


def build_parser():
    parser = Parser(description="Mooring consents on Marlborough District Council's register")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("lookup", help="the record for a mooring number or a consent number")
    one.add_argument("number", nargs="*", help="mooring number, such as 1669")
    one.add_argument("--consent", action="append", default=[], help="consent number, such as 071149.01, or 071149 for all its parts")
    one.set_defaults(go=lookup)
    many = commands.add_parser("search", help="records by map box, consent status or type")
    many.add_argument("--status", choices=STATUSES, help="consent status; 'none' is records with no status")
    many.add_argument("--club", action="store_true", help="only records marked as club moorings")
    many.add_argument("--stern-tie", action="store_true", help="only records marked as stern tie moorings")
    many.add_argument("--limit", type=limit, default=50, help="1 to 5000, default 50")
    add_spatial_arguments(many)
    many.set_defaults(go=search)
    count = commands.add_parser("summary", help="how many records have each consent status and decision")
    count.set_defaults(go=summary)
    for command in (one, many, count):
        command.add_argument("--timeout", type=int, default=20, choices=range(1, 61), metavar="1-60", help="seconds for each request")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv=None):
    return run(sys.argv[1:] if argv is None else argv, build_parser(), lambda args: args.go(args), show,
               source_url=LAYER, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
