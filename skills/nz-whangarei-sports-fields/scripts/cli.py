#!/usr/bin/env python3
"""Whangarei District Council sports field closures."""
from __future__ import annotations

import re

import arcgis
from arcgis import Answer, ArgumentParser, SourceError

LAYER = "https://services1.arcgis.com/RfTgcgHraFPg7Fq4/arcgis/rest/services/Is_the_Game_On_view/FeatureServer/0"
ITEM = "caf5684b79c34380bb2a8b4d0dca1bba"
PUBLISHER = "Whangarei District Council"
LICENCE = "Personal, informational and non-commercial use only (Whangarei District Council website terms)"
PAGE = "https://www.wdc.govt.nz/Community/Facilities/Parks-and-recreation/Is-The-Game-On"
FIELDS = {"OBJECTID": "OID", "Ground_Name": "String", "Field_Name": "String",
          "Field_Status": "String", "EditDate": "Date"}
# Codes the council uses, and the --state words that find them.
STATES = {"open": {"Open"}, "closed": {"Closed", "Maintain", "Weather"}, "maintenance": {"Maintain"},
          "weather": {"Weather"}, "pending": {"Pending"}, "non-council": {"Non-Council"}}
KNOWN = set().union(*STATES.values())
PHONE = re.compile(r"\.?\s*(?:(?:phone|ph|call|contact)\b[.:]?\s*)?\+?\(?\d[\d\s()-]{5,}\d", re.I)
OLD_DAYS = 4  # the longest gap in the council's stated routine is Friday to Monday


def parse(feature, labels) -> dict:
    row = feature["attributes"]
    code = arcgis.required(row["Field_Status"])
    # One published value carries a staff phone number.
    label = PHONE.sub("", labels.get(code, code)).strip()
    code = PHONE.sub("", code).strip()
    if code.startswith("Non-Council"):
        code = "Non-Council"
    updated = arcgis.moment(row["EditDate"])
    name = arcgis.text(row["Field_Name"])
    ground = arcgis.text(row["Ground_Name"])
    if not (name or ground) or not label:
        raise ValueError("no field name or state")
    return {"ground": ground, "field": name, "field_state": label, "code": code,
            "last_updated": updated.isoformat(timespec="seconds") if updated else None}


def load():
    layer = arcgis.open_layer(LAYER, ITEM, FIELDS)
    rows = arcgis.read(LAYER, FIELDS, order="Ground_Name,Field_Name,OBJECTID")
    if not rows.features:
        raise SourceError("the council's field list is empty")
    labels = layer.domains["Field_Status"]
    records, skipped = arcgis.parse_each(rows.features, lambda feature: parse(feature, labels),
                                         names=("Ground_Name", "Field_Name"))
    dates = [record["last_updated"] for record in records if record["last_updated"]]
    if not dates:
        raise SourceError("no field states when it was updated")
    newest = max(arcgis.datetime.fromisoformat(value) for value in dates)
    age = (arcgis.now() - newest).days
    warnings = list(rows.warnings)
    if age >= OLD_DAYS:
        warnings.append(f"The newest change to any field was {age} days ago, on {newest:%d %B %Y}. "
                        "This list does not show today's condition.")
    unknown = sorted({record["code"] for record in records} - KNOWN)
    if unknown:
        warnings.append(f"New state codes this skill does not know: {', '.join(unknown)}. Shown as published.")
    return records, skipped, newest, warnings, rows.partial


def answer(results, loaded, **extra) -> Answer:
    _, skipped, newest, warnings, partial = loaded
    return Answer(source_url=LAYER, publisher=PUBLISHER, licence=LICENCE, results=results,
                  edited=newest, edited_means="newest change to any field in the list",
                  warnings=warnings, skipped=skipped, partial=partial, extra={"page": PAGE, **extra})


def fields(args) -> Answer:
    wanted = arcgis.words(args.name, "--name")
    loaded = load()
    found = [record for record in loaded[0]
             if arcgis.has_words(wanted, record["ground"], record["field"])
             and (not args.state or record["code"] in STATES[args.state])]
    if not found:
        loaded[3].append("No listed field matches. That says nothing about whether a field is open. "
                         "The grounds command lists every name.")
    return answer(found, loaded, fields_in_list=len(loaded[0]))


def grounds(args) -> Answer:
    loaded = load()
    totals: dict = {}
    for record in loaded[0]:
        row = totals.setdefault(record["ground"], {"ground": record["ground"], "fields": 0, "by_state": {}})
        row["fields"] += 1
        row["by_state"][record["field_state"]] = row["by_state"].get(record["field_state"], 0) + 1
    return answer(list(totals.values()), loaded, fields_in_list=len(loaded[0]))


def line(row) -> str:
    ground = row["ground"] or "(no ground name)"
    if "by_state" in row:
        return f"{ground}: " + ", ".join(f"{count} {state}" for state, count in row["by_state"].items())
    return f"{ground} | {row['field'] or '(no field name)'} | {row['field_state']} | updated {row['last_updated'] or 'unknown'}"


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("fields", help="field states, by name or state")
    one.add_argument("--name", help="words from the ground or field name")
    one.add_argument("--state", choices=sorted(STATES), help="only fields in this state")
    one.set_defaults(run=fields)
    two = sub.add_parser("grounds", help="every ground with its field counts")
    two.set_defaults(run=grounds)
    for command in (one, two):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (LAYER, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
