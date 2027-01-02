#!/usr/bin/env python3
"""List weed infestations the Department of Conservation has recorded."""
from __future__ import annotations

import sys

import doc_records
import gbif

DATASET = "81a36a1d-d504-4123-88c7-bb7f1fa2c123"
BASE = [("datasetKey", DATASET), ("country", "NZ")]
AREA = "infestation area of interest size"
NOTICE = ("The area is the size of the area DOC was looking at. It is not the ground the weed covers. "
          "Not detected means none was seen at that visit, not that the weed is gone.")


def infestation(record):
    row = {"species": record.get("scientificName"), "family": record.get("family"), **doc_records.common(record, DATASET)}
    area, seen = None, []
    for label, found in gbif.measurements(record).items():
        for value, unit in found:
            if label == AREA:
                if unit != "m2":
                    raise ValueError(f"The area is in {unit!r}, not m2")
                area = gbif.number(value)
            else:
                seen.append({"measure": label, "value": {"true": True, "false": False}.get(value) if unit == "boolean" else gbif.number(value),
                             "unit": None if unit == "boolean" else unit})
    row.update(area_of_interest_m2=area, measurements=seen)
    return row


def infestations(args):
    return doc_records.records(args, DATASET, BASE, "Plantae", infestation, notice=NOTICE)


def species(args):
    return doc_records.names(args, DATASET, BASE, "Plantae", "scientificName", "species")


def places(args):
    return doc_records.names(args, DATASET, BASE, "Plantae", "locality", "place", args.text)


def build_parser():
    parser = gbif.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=gbif.Parser)
    item = sub.add_parser("infestations", help="dated records, newest first", allow_abbrev=False)
    doc_records.filters(item)
    gbif.options(item, infestations)
    item = sub.add_parser("species", help="the weeds recorded, with numbers of records", allow_abbrev=False)
    doc_records.filters(item, species=False)
    item.set_defaults(run=species)
    item = sub.add_parser("places", help="the reserves and parks with records", allow_abbrev=False)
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
    for row in result["results"]:
        if "records" in row:
            print(f"{row.get('species') or row.get('place')} | {row['records']}")
            continue
        seen = ", ".join(f"{m['measure']} {m['value']}{' ' + m['unit'] if m['unit'] not in (None, 'count') else ''}" for m in row["measurements"])
        area = "not given" if row["area_of_interest_m2"] is None else f"{row['area_of_interest_m2']} m2"
        print(" | ".join(filter(None, [row["observed"], row["species"], row["recorded_as"], row["place"], row["region"], f"area of interest {area}", seen])))
    doc_records.footer(info)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return gbif.main(run(argv), argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
