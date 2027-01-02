#!/usr/bin/env python3
"""List what the Department of Conservation's pellet surveys found for ungulates, rabbits and hares."""
from __future__ import annotations

import sys

import doc_records
import gbif

UNGULATES = "1d46cc3e-31a2-40b6-bdaf-db20c4ab2967"
RABBITS = "beb6ce54-e5f7-4451-8950-ea74a8340ea3"
ANIMALS = {"hare": ("Lepus europaeus", "7952072"), "rabbit": ("Oryctolagus cuniculus", "2436940")}
MEASURES = {
    "total pellets sum": "pellets", "total pellets count": "pellets", "total groups sum": "pellet_groups",
    "plots present count": "plots_with_pellets", "plot number count": "plots_searched", "plots present pct": "plots_with_pellets_pct",
    "plot effort pct": "effort_pct", "faecal pellet index": "pellet_index", "line faecal pellet index avg": "line_pellet_index_average",
}
NOTICE = ("These are counts of droppings on small plots at one site and date, not counts of animals. "
          "Not detected means no pellets were recorded, not that there are no animals.")


def base(key):
    return [("datasetKey", key), ("country", "NZ")]


def survey(record, key, wanted="both"):
    row = doc_records.common(record, key)
    if key == UNGULATES:
        animal, own = "ungulates (deer, goats, tahr, chamois and others together)", ""
    else:
        animal = next((name for name, (species, _) in ANIMALS.items() if record.get("species") == species), None)
        if not animal:
            raise ValueError("The record is not about a rabbit or a hare")
        if wanted not in ("both", animal):
            raise ValueError(f"GBIF sent a {animal} record when asked for the other animal")
        own = animal + " "
    row = {"animal": animal, **row, "method": record.get("samplingProtocol"), "plot_radius_m": None, **dict.fromkeys(MEASURES.values())}
    if record.get("sampleSizeUnit") == "metres radius":
        row["plot_radius_m"] = gbif.number(record.get("sampleSizeValue"))
    for label, found in gbif.measurements(record).items():
        name = MEASURES.get(label.removeprefix(own))
        if name:
            row[name] = gbif.number(found[0][0])
    site = (record.get("verbatimLocality") or "").split(" | ")[0]
    row.update(habitat=record.get("habitat"), site=site.removeprefix("plot: ") if site.startswith("plot: ") else None)
    if row["plots_searched"] is None and (row["pellets"] is not None or row["plots_with_pellets"] is not None):
        row["note"] = "The number of plots searched is unknown."
    elif row["plots_searched"] is None:
        row["note"] = ("This row has no pellet or plot numbers. This method only records found or not found."
                       if own and row["plot_radius_m"] == 1 else "This row has no pellet or plot numbers, so the site may not have been searched.")
    return row


def ungulates(args):
    return doc_records.records(args, UNGULATES, base(UNGULATES), "Animalia", lambda r: survey(r, UNGULATES), notice=NOTICE)


def rabbits(args):
    own = base(RABBITS) + ([("speciesKey", ANIMALS[args.animal][1])] if args.animal != "both" else [])
    return doc_records.records(args, RABBITS, own, "Animalia", lambda r: survey(r, RABBITS, args.animal), counts=("samplingProtocol",),
                               count_extra=lambda _p, _t, facets: {"rows_by_method": facets["samplingProtocol"]}, notice=NOTICE)


def places(args):
    key = UNGULATES if args.survey == "ungulates" else RABBITS
    return doc_records.names(args, key, base(key), "Animalia", "locality", "place", args.text)


def build_parser():
    parser = gbif.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=gbif.Parser)
    item = sub.add_parser("ungulates", help="surveys of deer, goats and other hoofed animals together", allow_abbrev=False)
    doc_records.filters(item, species=False)
    gbif.options(item, ungulates)
    item = sub.add_parser("rabbits-hares", help="surveys of rabbits and hares", allow_abbrev=False)
    item.add_argument("--animal", choices=("rabbit", "hare", "both"), default="both")
    doc_records.filters(item, species=False)
    gbif.options(item, rabbits)
    item = sub.add_parser("places", help="the parks and reserves surveyed", allow_abbrev=False)
    item.add_argument("text", nargs="?", help="start of a word in the name")
    item.add_argument("--survey", choices=("ungulates", "rabbits-hares"), default="ungulates")
    doc_records.filters(item, species=False)
    item.set_defaults(run=places)
    for item in sub.choices.values():
        item.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def run(argv):
    return gbif.run(build_parser, argv, doc_records.PUBLISHER)


def show(result):
    info = result["meta"]
    doc_records.header(info)
    for row in result["results"]:
        if "records" in row:
            print(f"{row['place']} | {row['records']}")
            continue
        parts = [row["observed"], row["animal"].split(" (")[0], row["recorded_as"] or "result not given", row["place"], row["region"], f"site {row['site']}",
                 f"{row['method']}, {row['plot_radius_m']} m radius"]
        if row["plots_searched"] is None:
            parts.append(row["note"])
        else:
            effort = f" ({row['effort_pct']}% effort)" if row["effort_pct"] is not None else ""
            parts.append(f"{row['plots_searched']} plots searched{effort}")
        if row["plots_searched"] is None and row["effort_pct"] is not None:
            parts.append(f"{row['effort_pct']}% effort")
        counts = [f"{row['pellets']} pellets"] if row["pellets"] is not None else []
        if row["plots_with_pellets"] is not None:
            counts.append(f"{row['plots_with_pellets']} plots with pellets")
        if counts:
            parts.append(", ".join(counts))
        print(" | ".join(filter(None, parts)))
    doc_records.footer(info)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return gbif.main(run(argv), argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
