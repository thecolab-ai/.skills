#!/usr/bin/env python3
"""Nitrate measured in Waimakariri District Council drinking-water supplies, bore by bore."""
# Every answer has source_url, publisher, licence, retrieved_at and latest_data.
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import math
import re
import sys

import arcgis
import source
from source import InputError, SourceError, finish

from nztime import NZ  # noqa: E402  (source.py puts lib on the path)

SERVICE = ("https://gisservices.waimakariri.govt.nz/arcgis/rest/services/3Waters/"
           "Water_Supply_Serviced_Area_Nitrate_Reporting/MapServer")
TABLE = 2
HOSTS = ("gisservices.waimakariri.govt.nz",)
PUBLISHER = "Waimakariri District Council"
LICENCE = "CC BY 4.0"
FIELDS = ("OBJECTID", "Scheme", "Bore", "Date", "Determinand", "Nitrate", "Unit", "MAV_Value")
STALE_DAYS = 90  # samples are normally monthly
FIRST = "2022-01-01"


def today():
    return datetime.now(timezone.utc).astimezone(NZ).date()


def words(text):
    return re.findall(r"[a-z0-9]+", str(text).casefold().replace("'", "").replace("’", ""))


def text(value):
    return " ".join(value.split()) if isinstance(value, str) and value.strip() else None


def amount(value):
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
    return value if good else None


def a_day(value):
    """A plain date, or None."""
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return None


def load(meta):
    samples, skipped = [], []
    for cells, _ in arcgis.rows(SERVICE, TABLE, FIELDS, HOSTS):
        scheme, bore, day = text(cells["Scheme"]), text(cells["Bore"]), a_day(cells["Date"])
        value, unit = amount(cells["Nitrate"]), text(cells["Unit"])
        problems = [name for name, found in (("scheme", scheme), ("sampling place", bore), ("date", day), ("value", value),
                                             ("unit", unit)) if found is None]
        if day and day > today().isoformat():
            problems.append("date in the future")
        if problems:
            skipped.append((scheme, bore, f"row {cells['OBJECTID']} ({scheme or 'no scheme'}, {bore or 'no place'}, {day or 'no date'}): "
                            f"bad or missing {', '.join(problems)}"))
            continue
        samples.append({"scheme": scheme, "sampling_place": bore, "sample_date": day, "measured": text(cells["Determinand"]) or "not stated",
                        "value": value, "unit": unit, "mav_listed_by_council": amount(cells["MAV_Value"])})
    if not samples:
        raise SourceError("the nitrate table has no readable samples")
    samples.sort(key=lambda r: (r["scheme"], r["sampling_place"], r["sample_date"]))
    meta["latest_data"] = max(r["sample_date"] for r in samples)
    return samples, skipped


def pick(samples, key, wanted, what):
    """Names under `key` that match. An exact name wins over names that only contain the words."""
    names = sorted({r[key] for r in samples})
    asked = [w for w in words(wanted) if w not in ("no", "the")]
    exact = [n for n in names if words(n) == words(wanted)]
    found = exact or [n for n in names if asked and set(asked) <= set(words(n))]
    if not found:
        raise InputError(f"no {what} matches {wanted!r}. The council lists: " + "; ".join(names))
    return found


def choose(args, meta):
    """Samples for the scheme and place asked for, and the bad rows that belong with them."""
    samples, skipped = load(meta)
    warnings = []
    if args.scheme:
        schemes = pick(samples, "scheme", args.scheme, "water supply")
        if len(schemes) > 1:
            warnings.append(f"{args.scheme!r} matches {len(schemes)} supplies: " + "; ".join(schemes))
        samples = [r for r in samples if r["scheme"] in schemes]
        skipped = [s for s in skipped if s[0] is None or s[0] in schemes]
    if args.place:
        places = pick(samples, "sampling_place", args.place, "sampling place")
        samples = [r for r in samples if r["sampling_place"] in places]
        skipped = [s for s in skipped if s[1] is None or s[1] in places]
    meta["latest_data"] = max(r["sample_date"] for r in samples)
    old = {}
    for r in samples:
        place = (r["scheme"], r["sampling_place"])
        old[place] = max(old.get(place, ""), r["sample_date"])
    limit = (today() - timedelta(days=STALE_DAYS)).isoformat()
    warnings += [f"OLD: the newest sample listed for {scheme}, {bore} is from {day}." for (scheme, bore), day in sorted(old.items()) if day < limit]
    return samples, [s[2] for s in skipped], warnings


def do_schemes(args, meta):
    samples, skipped = load(meta)
    grouped = {}
    for r in samples:
        grouped.setdefault(r["scheme"], {}).setdefault(r["sampling_place"], []).append(r["sample_date"])
    results = [{"scheme": scheme, "sampling_places": [{"name": place, "samples": len(days), "first": days[0], "newest": days[-1]}
                                                     for place, days in places.items()]} for scheme, places in grouped.items()]
    return finish(meta, results, [s[2] for s in skipped])


def do_latest(args, meta):
    samples, skipped, warnings = choose(args, meta)
    newest = {}
    for r in samples:
        key = (r["scheme"], r["sampling_place"], r["measured"])
        newest[key] = max(newest.get(key, ""), r["sample_date"])
    # Two samples can be listed for one place and day. Both are returned.
    results = [r for r in samples if r["sample_date"] == newest[r["scheme"], r["sampling_place"], r["measured"]]]
    results.sort(key=lambda r: (r["scheme"], [-ord(c) for c in r["sample_date"]], r["sampling_place"]))
    months = {r["sample_date"][:7] for r in results}
    if len(months) > 1:
        warnings.append("Places were last sampled in different months. Give the date with each value.")
    return finish(meta, results, skipped, warnings)


def do_history(args, meta):
    samples, skipped, warnings = choose(args, meta)
    end = args.to or max(r["sample_date"] for r in samples)
    if args.to is None and args.since and args.since > end:
        end = today().isoformat()
    start = args.since
    if start is None:
        last = date.fromisoformat(end)
        start = (last - timedelta(days=365)).isoformat()
        if any(r["sample_date"] < start for r in samples):
            warnings.append(f"Shows one year. Use --from for older samples, back to {min(r['sample_date'] for r in samples)}.")
    if start > end:
        raise InputError(f"the first date {start} is after the last date {end}")
    results = sorted((r for r in samples if start <= r["sample_date"] <= end), key=lambda r: (r["sample_date"], r["scheme"], r["sampling_place"]))
    meta.update({"from": start, "to": end, "total": len(samples)})
    return finish(meta, results, skipped, warnings)


def day_option(value):
    found = a_day(value)
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", value) or found is None or not FIRST <= found <= today().isoformat():
        raise ValueError(value)
    return found


day_option.__name__ = "past date (YYYY-MM-DD)"


def build_parser():
    parser = source.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=source.Parser)
    schemes = sub.add_parser("schemes", help="water supplies, their sampling places and sample dates")
    latest = sub.add_parser("latest", help="newest sample from each place")
    latest.add_argument("scheme", nargs="?", help="water supply, such as Rangiora (default: all)")
    history = sub.add_parser("history", help="samples over time for one supply")
    history.add_argument("scheme", help="water supply, such as Rangiora")
    history.add_argument("--from", dest="since", type=day_option, help="first date, YYYY-MM-DD (default: one year of samples)")
    history.add_argument("--to", type=day_option, help="last date, YYYY-MM-DD")
    for command in (latest, history):
        command.add_argument("--place", help="one bore or treatment plant, or words from its name")
    for command in (schemes, latest, history):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


HANDLERS = {"schemes": do_schemes, "latest": do_latest, "history": do_history}


def lookup(argv):
    return source.lookup(build_parser(), HANDLERS, argv, f"{SERVICE}/{TABLE}", PUBLISHER, LICENCE)


def line(r):
    if "sampling_places" in r:
        return f"{r['scheme']}: " + "; ".join(f"{p['name']} ({p['samples']} samples, {p['first']} to {p['newest']})" for p in r["sampling_places"])
    limit = f" (MAV listed by the council: {r['mav_listed_by_council']})" if r["mav_listed_by_council"] is not None else ""
    return f"{r['sample_date']}  {r['scheme']}, {r['sampling_place']}: {r['measured']} {r['value']} {r['unit']}{limit}"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return source.show(lookup(argv), argv, line)


if __name__ == "__main__":
    raise SystemExit(main())
