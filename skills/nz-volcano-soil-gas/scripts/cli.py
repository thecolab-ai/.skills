#!/usr/bin/env python3
"""Find GeoNet soil gas surveys at New Zealand volcanoes and read their measurements."""
import json
import math
import re
from datetime import date
from pathlib import Path

from source import Invalid, Parser, fetch, iso_date, note_skipped, nzfetch, nztime, plain, positive, rows, run

HOSTS = ("raw.githubusercontent.com",)
FOLDER = "https://github.com/GeoNet/data/tree/main/soil-gas"
RAW = "https://raw.githubusercontent.com/GeoNet/data/main/soil-gas/"
PAGE = "https://github.com/GeoNet/data/blob/main/soil-gas/"
PUBLISHER = "GeoNet (Earth Sciences New Zealand)"
LICENCE = ("Creative Commons Attribution 3.0 New Zealand. Acknowledge GeoNet and its sponsors. "
           "DOI 10.21420/PSP7-KW60 (asked for by GeoNet's README) or 10.21420/yesa-wb42 (this dataset)")
BUILT_IN = Path(__file__).resolve().parents[1] / "references" / "surveys.json"
NAME = re.compile(r"([A-Za-z]+)(?:-([A-Za-z]+))?_(\d{4}-\d{2}-\d{2})(?:_(\d{4}-\d{2}-\d{2}))?")
GASES = {"co2": "CO2", "h2s": "H2S", "ch4": "CH4", "temperature": "GroundTemperature"}
FIELDS = {"CO2": "co2_g_m2_day", "CH4": "ch4_g_m2_day", "H2S": "h2s_g_m2_day",
          "GroundTemperature": "ground_temperature_c"}
HOT = 150  # hotter than ground at 10 cm depth can plausibly be
POINT_NOTE = "Measurement numbers belong to one survey. The same number in another survey is a different spot."


def today():
    return nztime.now().date()


def spaced(name):
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)


def describe(stem):
    """Place and local dates, which GeoNet writes in the file name."""
    parts = NAME.fullmatch(stem)
    if not parts:
        raise ValueError(f"unexpected file name {stem}")
    start = date.fromisoformat(parts[3])
    end = date.fromisoformat(parts[4]) if parts[4] else start
    if end < start:
        raise ValueError(f"dates out of order in {stem}")
    return {"survey": stem, "volcano": spaced(parts[1]), "area": spaced(parts[2]) if parts[2] else None,
            "start_date": start.isoformat(), "end_date": end.isoformat(), "map": f"{PAGE}{stem}.png",
            "source_url": f"{RAW}{stem}.csv"}


def built_in():
    held = json.loads(BUILT_IN.read_text(encoding="utf-8"))
    return [describe(s) for s in held["surveys"]], held["retrieved_at"]


def catalogue():
    good, as_at = built_in()
    good.sort(key=lambda r: (r["end_date"], r["survey"]), reverse=True)
    return good, {"source_url": FOLDER, "retrieved_at": as_at, "partial": False, "notes": [
        f"This list is built into the skill and was checked against GeoNet's folder on {as_at[:10]}. "
        f"Newer surveys may exist: {FOLDER}"]}


def place(r):
    return plain(f"{r['volcano']} {r['area'] or ''}")


# Words people add to a name that GeoNet's file names leave out.
EXTRA = {"mt", "mt.", "mount", "lake", "island", "volcano", "the"}


def words_in(text):
    words = plain(text).split()
    return [w for w in words if w not in EXTRA] or words


def surveys(args):
    if args.start and args.end and args.start > args.end:
        raise Invalid("--from is after --to")
    held, meta = catalogue()
    found = held
    if args.place:
        found = [r for r in held if all(w in place(r) for w in words_in(args.place))]
        if not found:
            raise Invalid(f"no survey place matches {args.place!r}. Whakaari/White Island readings are not in this "
                          "folder. Volcanoes and areas in the list: "
                          + ", ".join(sorted({r["volcano"] + (f" {r['area']}" if r["area"] else "") for r in held})))
    found = [r for r in found if (not args.start or r["end_date"] >= args.start.isoformat())
             and (not args.end or r["start_date"] <= args.end.isoformat())]
    meta.update(latest_data=held[0]["end_date"], total=len(found), surveys_in_list=len(held))
    if not found:
        meta["notes"].append("No survey in this list matches that period.")
    return found, meta


def value(row, column):
    """(number or None, the printed words when they are not a number)."""
    text = (row.get(column) or "").strip()
    if not text:
        return None, None
    try:
        number = float(text)
    except ValueError:
        return None, text
    if not math.isfinite(number):
        return None, text
    return number, None


def read(row):
    east, north = float(row["NZTM-mE"]), float(row["NZTM-mN"])
    if not (1_000_000 <= east <= 3_000_000 and 4_700_000 <= north <= 7_500_000):
        raise ValueError("coordinates outside New Zealand")
    record = {"measurement": row["MeasurementNumber"].strip(), "nztm_east_m": east, "nztm_north_m": north}
    remarks = []
    for column, field in FIELDS.items():
        if column in row:
            record[field], words = value(row, column)
            if words:
                remarks.append(f"{field} is printed as {words!r}")
    if (record.get("ground_temperature_c") or 0) > HOT:
        remarks.append("ground temperature looks like an error in the source")
    record["remarks"] = remarks
    return record


def choose(text):
    """One survey by its exact name, or by words that fit only one."""
    held, _ = catalogue()
    exact = [r for r in held if r["survey"].casefold() == text.strip().casefold()]
    if exact:
        return exact[0]
    if NAME.fullmatch(text.strip()):
        try:
            return describe(text.strip())  # newer than the built-in list: ask GeoNet for the file itself
        except ValueError as exc:
            raise Invalid(f"{text!r} is not a survey name: {exc}") from exc
    words = words_in(text)
    fits = [r for r in held if all(w in f"{place(r)} {plain(r['survey'])}" for w in words)]
    if len(fits) != 1:
        raise Invalid((f"{len(fits)} surveys match {text!r}" if fits else f"no survey matches {text!r}")
                      + ". Use a survey name from the surveys command"
                      + (": " + ", ".join(r["survey"] for r in fits[:15]) if fits else "."))
    return fits[0]


def survey(args):
    chosen = choose(args.survey)
    try:
        text = fetch(chosen["source_url"], HOSTS)
    except nzfetch.UnexpectedReply as exc:
        if exc.status == 404 and chosen not in built_in()[0]:
            raise Invalid(f"GeoNet has no survey file named {chosen['survey']}") from exc
        raise
    good, skipped = rows(text, ("MeasurementNumber", "NZTM-mE", "NZTM-mN", "CO2"), read)
    held = [name for name, field in FIELDS.items() if field in good[0]]
    meta = {"source_url": chosen["source_url"], "latest_data": chosen["end_date"], "survey": chosen,
            "measured_in_this_survey": held,
            "units": {"gas": "g/m2/day", "temperature": "degrees C at about 10 cm depth", "coordinates": "NZTM2000 metres"},
            "measurements_in_survey": len(good) + len(skipped),
            "readings": {f: sum(r[f] is not None for r in good) for f in (FIELDS[n] for n in held)},
            "notes": [POINT_NOTE]}
    if args.highest:
        column = GASES[args.highest]
        if column not in held:
            raise Invalid(f"{args.highest} was not measured in {chosen['survey']}. It has " + ", ".join(held))
        good = sorted((r for r in good if r[FIELDS[column]] is not None), key=lambda r: -r[FIELDS[column]])
    flagged = [r["measurement"] for r in good if r["remarks"]]
    if flagged:
        meta["notes"].append("Read the remarks on measurement(s) " + ", ".join(flagged[:15]) + ".")
    meta.update(total=len(good), returned=min(len(good), args.limit), truncated=len(good) > args.limit)
    if meta["truncated"]:
        meta["notes"].append(f"Showing {args.limit} of {len(good)} measurements. Raise --limit for the rest.")
    note_skipped(meta, skipped)
    return good[:args.limit], meta


def answer(args):
    return surveys(args) if args.command == "surveys" else survey(args)


def show(args, found, meta):
    if args.command == "surveys":
        for r in found:
            days = r["start_date"] + (f" to {r['end_date']}" if r["end_date"] != r["start_date"] else "")
            print(f"{days}  {r['volcano']}{', ' + r['area'] if r['area'] else ''}  {r['survey']}")
        if not found:
            print("No surveys matched.")
        return
    s = meta["survey"]
    print(f"{s['volcano']}{', ' + s['area'] if s['area'] else ''}, {s['start_date']} to {s['end_date']}. "
          f"{meta['measurements_in_survey']} measurements. Gas in g/m2/day, temperature in degrees C at 10 cm.")
    for r in found:
        shown = [f"{n} {'not measured' if r[f] is None else format(r[f], 'g')}" for n, f in FIELDS.items() if f in r]
        print(f"  {r['measurement']}  E {r['nztm_east_m']:.0f} N {r['nztm_north_m']:.0f}  " + "  ".join(shown)
              + (f"  [{'; '.join(r['remarks'])}]" if r["remarks"] else ""))
    print("Map:", s["map"])


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    many = sub.add_parser("surveys", help="list surveys, newest first")
    many.add_argument("--place", help="part of a volcano or area name, such as Tongariro")
    many.add_argument("--from", dest="start", type=iso_date, help="first New Zealand date, YYYY-MM-DD")
    many.add_argument("--to", dest="end", type=iso_date, help="last New Zealand date, YYYY-MM-DD")
    one = sub.add_parser("survey", help="measurements of one survey")
    one.add_argument("survey", help="survey name from the surveys command")
    one.add_argument("--highest", choices=tuple(GASES), help="highest readings of this kind first")
    one.add_argument("--limit", type=positive, default=30, help="measurements to return (default 30)")
    for command in (many, one):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, FOLDER, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
