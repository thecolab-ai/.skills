#!/usr/bin/env python3
"""List what the Department of Conservation saw and heard in five-minute bird counts."""
from __future__ import annotations

import sys

import doc_records
import gbif

DATASET = "a4c15391-5442-4baa-9bd6-c4d016810a49"
# The dataset repeats its counts as one row for each site. Only the rows for each station are used.
BASE = [("datasetKey", DATASET), ("country", "NZ"), ("datasetName", "NZ DOC: Tier1 Bird 5min Count")]
COUNTS = {"heard count": "heard", "seen count": "seen", "near count": "near", "far count": "far", "very far count": "very_far",
          "distance unknown count": "distance_unknown"}
CONDITIONS = {"temperature", "wind", "sun overhead", "other noise", "precipitation type", "precipitation level"}
NOTICE = ("Each row is one species in one five-minute count at one station. DOC says the counts should not be added up or used to work out "
          "how many birds there are.")


def pairs(text):
    """DOC packs several facts in one line: 'plot: L159 | station: P'."""
    out = {}
    for part in (text or "").split(" | "):
        name, found, value = part.partition(": ")
        if found and value.strip() not in ("", "NA"):
            out[name.strip()] = value.strip()
    return out


def count(record):
    row = {"species": record.get("scientificName"), **doc_records.common(record, DATASET)}
    status = row.pop("recorded_as")
    station, remarks = pairs(record.get("verbatimLocality")), pairs(record.get("eventRemarks"))
    total = gbif.number(record.get("organismQuantity"))
    if remarks.get("station not measured") == "Y":
        outcome, total = "station not measured", None
    elif status == "detected":
        outcome = "recorded"
    elif total == 0:
        outcome = "counted, species not found" if row["species"] else "counted, no species recorded"
    else:
        outcome = None
    row.update(outcome=outcome, not_measured_reason=remarks.get("reason not measured"), birds_counted=total,
               **dict.fromkeys(COUNTS.values()), minutes=gbif.number(record.get("sampleSizeValue")) if record.get("sampleSizeUnit") == "minutes" else None,
               plot=station.get("plot"), station=station.get("station"), conditions={})
    for label, found in gbif.measurements(record).items():
        if label in COUNTS:
            row[COUNTS[label]] = gbif.number(found[0][0])
        elif label in CONDITIONS:
            values = [value for value, _unit in found if value]
            if values:
                row["conditions"][label] = "; ".join(values)
    if outcome == "recorded" and not row["species"]:
        row["note"] = "GBIF could not match the name DOC gave. It is in the record at gbif_record with /verbatim added."
    return row


def totals(_params, tally, facets, rows):
    if rows is not None:
        return {"rows_with_a_bird": sum(r["outcome"] == "recorded" for r in rows),
                "counts_of_zero": sum((r["outcome"] or "").startswith("counted,") for r in rows),
                "stations_not_measured": sum(r["outcome"] == "station not measured" for r in rows)}
    empty = facets["organismQuantity"].get("0.0", 0)
    return {"rows_with_a_bird": tally.get("detected", 0), "counts_of_zero": empty,
            "stations_not_measured": tally.get("not detected", 0) - empty}


def counts(args):
    return doc_records.records(args, DATASET, BASE, "Animalia", count, counts=("organismQuantity",), count_extra=totals, notice=NOTICE)


def species(args):
    return doc_records.names(args, DATASET, BASE, "Animalia", "scientificName", "species")


def places(args):
    return doc_records.names(args, DATASET, BASE, "Animalia", "locality", "place", args.text)


def build_parser():
    parser = gbif.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=gbif.Parser)
    item = sub.add_parser("counts", help="birds seen and heard by station", allow_abbrev=False)
    doc_records.filters(item)
    gbif.options(item, counts)
    item = sub.add_parser("species", help="the birds recorded, with numbers of rows", allow_abbrev=False)
    doc_records.filters(item, species=False)
    item.set_defaults(run=species)
    item = sub.add_parser("places", help="the parks and reserves with counts", allow_abbrev=False)
    item.add_argument("text", nargs="?", help="start of a word in the name")
    doc_records.filters(item)
    item.set_defaults(run=places)
    for item in sub.choices.values():
        item.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def run(argv):
    return gbif.run(build_parser, argv, doc_records.PUBLISHER)


def show(result):
    info = result["meta"]
    doc_records.header(info)
    if info.get("rows_with_a_bird") is not None:
        print(f"{info['rows_with_a_bird']} rows with a bird, {info['counts_of_zero']} counts of zero, "
              f"{info['stations_not_measured']} stations not measured")
    for row in result["results"]:
        if "records" in row:
            print(f"{row.get('species') or row.get('place')} | {row['records']}")
            continue
        told = [f"{name.replace('_', ' ')} {row[name]}" for name in COUNTS.values() if row[name] is not None]
        print(" | ".join(filter(None, [row["observed"], row["species"] or "no species name", row["outcome"] or "outcome not given", ", ".join(told),
                                       row["not_measured_reason"], row["place"], row["region"], f"plot {row['plot']} station {row['station']}"])))
    doc_records.footer(info)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return gbif.main(run(argv), argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
