#!/usr/bin/env python3
"""List what the Department of Conservation's possum monitoring devices recorded: chewcards, waxtags and traps."""
from __future__ import annotations

import re
import sys

import doc_records
import gbif

DATASET = "a7944eb7-727a-4a1c-9c7d-208bc9e53cb7"
# The dataset also holds two site summaries. They say "not detected" even where no device was set, so they are not used.
BASE = [("datasetKey", DATASET), ("country", "NZ"), ("datasetName", "NZ DOC: Tier1 Possum")]
DEVICES = {"chewcard": "possum chewcard", "waxtag": "possum waxtag", "trap": "possum trap"}
SIGN, NONE, NO_READING = "possum sign", "no possum sign", "no reading"
UNREADABLE = "OCCURRENCE_STATUS_UNPARSABLE"  # GBIF's mark on DOC's "not applicable" rows, which it then files as detected
NOTICE = ("Each row is one device on one night. The results are not a count of possums, and they are not a rate or an index. "
          "'no reading' means the device was not set or was lost, so it says nothing about possums.")


def pairs(text):
    """DOC packs several facts in one line: 'plot: AY131 | station: MM'."""
    out = {}
    for part in (text or "").split(" | "):
        name, found, value = part.partition(": ")
        if found and value.strip() not in ("", "NA"):
            out[name.strip()] = value.strip()
    return out


def device(record):
    row = doc_records.common(record, DATASET)
    status = row.pop("recorded_as")
    kind = {v: k for k, v in DEVICES.items()}.get(record.get("samplingProtocol"))
    told = re.fullmatch(r"night (\d+) result: (.+)", record.get("occurrenceRemarks") or "")
    if not kind or not told:
        raise ValueError("The record does not say what a possum device showed")
    site, item, line = pairs(record.get("verbatimLocality")), pairs(record.get("fieldNotes")), pairs(record.get("eventRemarks"))
    if told[2] in ("Device not set", "Device lost"):
        outcome = NO_READING
    elif status is None:
        raise ValueError("The device has a result but no readable occurrence status")
    else:
        outcome = SIGN if status == "detected" else NONE
    found = {label: values[0] for label, values in gbif.measurements(record).items()}
    weight, unit = found.get(f"night {told[1]} weight", (None, None))
    rain = found.get("rain overnight", ("NA", None))[0]
    return {
        "observed": row.pop("observed"), "device": kind, "outcome": outcome, "result": told[2], "night": int(told[1]), **row,
        "plot": site.get("plot"), "line": site.get("station"), "device_number": gbif.number(item.get("device nbr")), "device_position": item.get("device set desc"),
        "possum_weight_g": gbif.number(weight) if unit == "g" else None, "rain_overnight": None if rain == "NA" else rain,
        "line_measured": {"N": True, "Y": False}.get(line.get("transect not measured")), "line_not_measured_reason": line.get("reason not measured"),
    }


def totals(rows, tally, facets):
    """Exact totals. GBIF files DOC's unset devices as detected, so they are taken out here."""
    unread = facets["issue"].get(UNREADABLE, 0)
    sign, none = tally.get("detected", 0) - unread, tally.get("not detected", 0)
    if sign < 0:
        raise ValueError("GBIF's totals do not add up, so its handling of unset devices has probably changed")
    if rows is not None:
        sign, none, unread = (sum(r["outcome"] == outcome for r in rows) for outcome in (SIGN, NONE, NO_READING))
    tally.clear()
    tally.update({SIGN: sign, NONE: none, NO_READING: unread})
    return {"records_by_device": {name: facets["samplingProtocol"].get(value, 0) for name, value in DEVICES.items()}}


def chosen(args):
    return BASE + ([("samplingProtocol", DEVICES[args.device])] if args.device != "all" else [])


def devices(args):
    return doc_records.records(args, DATASET, chosen(args), "Animalia", device, counts=("issue", "samplingProtocol"), count_extra=totals, notice=NOTICE)


def places(args):
    return doc_records.names(args, DATASET, chosen(args), "Animalia", "locality", "place", args.text)


def build_parser():
    parser = gbif.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=gbif.Parser)
    item = sub.add_parser("devices", help="what each device showed, newest first", allow_abbrev=False)
    gbif.options(item, devices)
    item = sub.add_parser("places", help="the parks and reserves with devices", allow_abbrev=False)
    item.add_argument("text", nargs="?", help="start of a word in the name")
    item.set_defaults(run=places)
    for item in sub.choices.values():
        doc_records.filters(item, species=False)
        item.add_argument("--device", choices=(*DEVICES, "all"), default="all")
        item.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def run(argv):
    return gbif.run(build_parser, argv, doc_records.PUBLISHER)


def show(result):
    info = result["meta"]
    doc_records.header(info)
    if info.get("records_by_device"):
        print("By device: " + ", ".join(f"{name} {count}" for name, count in info["records_by_device"].items()))
    for row in result["results"]:
        if "records" in row:
            print(f"{row['place']} | {row['records']}")
            continue
        print(" | ".join(filter(None, [row["observed"], f"{row['device']} {row['device_number']}", row["outcome"], f"night {row['night']}: {row['result']}",
                                       f"{row['possum_weight_g']} g" if row["possum_weight_g"] else None, row["place"], row["region"], f"plot {row['plot']} line {row['line']}",
                                       f"line not measured: {row['line_not_measured_reason']}" if row["line_measured"] is False else None])))
    doc_records.footer(info)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return gbif.main(run(argv), argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
