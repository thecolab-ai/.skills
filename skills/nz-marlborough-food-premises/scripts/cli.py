#!/usr/bin/env python3
"""Food businesses on Marlborough District Council's licence map."""
from __future__ import annotations

from collections import Counter
import re
import sys
import unicodedata

from kit import Changed, InputError, Parser, run
from mdcgis import LICENCE, PUBLISHER, ROOT, inside, place, read
from provenance import add_spatial_arguments

LAYER = f"{ROOT}/4"
PROGRAMMES = {"fcp": "Food Control Plan", "np1": "National Programme Level 1", "np2": "National Programme Level 2", "np3": "National Programme Level 3"}
PLACEHOLDER = "Seymour Street Blenheim"
FRESHNESS = "The council says this map is rebuilt overnight. It gives no date for the data or for any registration."
NOT_LISTED = ("Not listed here does not mean unregistered: a business can be listed under its company name, "
              "or be registered with the Ministry for Primary Industries or another council.")


def words(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    found = re.findall(r"[a-z0-9]+", re.sub(r"['`]", "", text.replace("&", " and ")))
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found]


def fits(ask, text):
    """Every word asked for starts a word of the text, or the whole phrase is there without its spaces."""
    have = words(text)
    return all(any(h.startswith(w) for h in have) for w in ask) or len("".join(ask)) > 3 and "".join(ask) in "".join(have)


def tidy(text):
    return re.sub(r"[\s.]+$", "", " ".join(str(text).split())) or None if text else None


def food(timeout):
    """(food rows, counts of the other licence types on the same map)."""
    rows, others = [], Counter()
    for feature in read(LAYER, ["Name", "Address", "Description"], timeout):
        data = feature["attributes"]
        kind = tidy(data.get("Description"))
        if kind and not re.search(r"\bfood\b|national programme", kind, re.I):
            others[kind] += 1
            continue
        lon, lat = place(feature)
        row = {"name": tidy(data.get("Name")), "address": tidy(data.get("Address")), "registration": kind, "lon": lon, "lat": lat}
        if row["address"] == PLACEHOLDER:
            row["address_note"] = "General address that the register gives to many mobile and market traders. Use the map position."
        rows.append(row)
    if not rows:
        raise Changed("the licence map lists no food businesses")
    return sorted(rows, key=lambda r: (words(r["name"]), r["address"] or "")), others


def common(rows, others):
    blank = [r["name"] or r["address"] or "unnamed record" for r in rows if not (r["name"] and r["registration"])]
    lost = [r["name"] or "unnamed record" for r in rows if r["lon"] is None]
    warnings = []
    if blank:
        warnings.append(f"PARTIAL: the source gives no name or no registration type for: {', '.join(blank)}")
    if lost:
        warnings.append(f"PARTIAL: no usable map position for: {', '.join(lost)}")
    return {"food_records": len(rows), "other_licence_types": dict(others), "incomplete": blank, "without_position": lost,
            "partial": bool(blank or lost), "data_date": None, "data_date_note": FRESHNESS, "warnings": warnings}


def search(args):
    rows, others = food(args.timeout)
    meta = common(rows, others)
    asks = {"name": words(args.name), "address": words(args.address)}
    for given, key in ((args.name, "name"), (args.address, "address")):
        if given is not None and not asks[key]:
            raise InputError(f"{given!r} has no letters or digits to search for")
    hits = [r for r in rows if all(fits(a, r[k]) for k, a in asks.items() if a)
            and (not args.programme or r["registration"] == PROGRAMMES[args.programme])
            and (not args.bbox or inside(r, args.bbox))]
    meta["matched"], meta["truncated"] = len(hits), len(hits) > args.limit
    if meta["truncated"]:
        meta["partial"] = True
        meta["warnings"].append(f"PARTIAL: the first {args.limit} of {len(hits)} matches. Raise --limit or narrow the search.")
    if args.name and not hits:
        meta["warnings"].append(NOT_LISTED)
    return hits[:args.limit], meta


def programmes(args):
    rows, others = food(args.timeout)
    counts = Counter(r["registration"] or "not given" for r in rows)
    return [{"registration": k, "records": n} for k, n in counts.most_common()], common(rows, others)


def show(payload):
    for row in payload["results"]:
        if "records" in row:
            print(f"{row['records']:>4}  {row['registration']}")
        else:
            print(f"{row['name'] or '(no name given)'}\n  {row['address'] or 'address not given'}{' (general address: see the map position)' if 'address_note' in row else ''}\n  Map position {row['lat']}, {row['lon']}\n  {row['registration'] or 'registration type not given'}")
    meta = payload["meta"]
    if "matched" in meta:
        print(f"{meta['matched']} of {meta['food_records']} food records match.")
    print(meta["data_date_note"])


def limit(text):
    number = int(text)
    if not 1 <= number <= 1000:
        raise ValueError
    return number


def build_parser():
    parser = Parser(description="Food businesses on Marlborough District Council's licence map")
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("search", help="find food businesses by name, address, programme or map box")
    find.add_argument("name", nargs="?", help="words from the business name")
    find.add_argument("--address", help="words from the street or town, such as Picton")
    find.add_argument("--programme", choices=sorted(PROGRAMMES), help="; ".join(f"{k}: {v}" for k, v in PROGRAMMES.items()))
    find.add_argument("--limit", type=limit, default=50, help="1 to 1000, default 50")
    add_spatial_arguments(find)
    find.set_defaults(go=search)
    count = commands.add_parser("programmes", help="how many food records are under each programme")
    count.set_defaults(go=programmes)
    for command in (find, count):
        command.add_argument("--timeout", type=int, default=20, choices=range(1, 61), metavar="1-60", help="seconds for each request")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv=None):
    return run(sys.argv[1:] if argv is None else argv, build_parser(), lambda args: args.go(args), show,
               source_url=LAYER, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
