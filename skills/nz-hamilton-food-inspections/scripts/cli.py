#!/usr/bin/env python3
"""Hamilton City Council's food business inspections and audits."""
from __future__ import annotations

from datetime import timedelta
import re

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError

BASE = "https://services1.arcgis.com/R6s0QqCMQdwKY6yp/arcgis/rest/services"
PREMISES = BASE + "/Food_Premise/FeatureServer/0"
ACTIONS = BASE + "/Food_Premise_Verification/FeatureServer/0"
ITEMS = {PREMISES: "3cba290b4e7e457e83830a46c4051c92", ACTIONS: "a570cb2be81c4c3a9f058d14eb045b0e"}
PUBLISHER = "Hamilton City Council"
LICENCE = "CC BY 4.0, Hamilton City Council"
STATEMENT = ("This work is derived entirely or in part from Hamilton City Council data; the provided information may be "
             "updated at any time, and may at times be out of date, inaccurate, and/or incomplete.")
PREMISE_FIELDS = {"FID": "OID", "Account_Number": "String", "Food_Premise_Name": "String", "Status": "String",
                  "Premise_Type": "String", "Verification_Frequency_Description": "String"}
ACTION_FIELDS = {"FID": "OID", "Food_Premise_Account_Number": "String", "Action_Code": "String",
                 "Action_Description": "String", "Completed_Date": "Date", "Inspected_Date": "Date",
                 "Result_Code": "String", "Result_Description": "String"}
STATES = {"active": "Active", "inactive": "Inactive", "suspended": "Suspended - Voluntary"}
PAPERWORK = {"ALDG", "FAAL", "FPFM", "FPRA", "IAPP"}
INTERVENTION = "RAI"  # listed in a history, but closing one is not an audit result
CLOSED_ONLY = {"COMP", "272C", "272A", None}
OLD_DAYS = 3 * 365
ACCOUNT = r"\d{3}\.\d{4}\.\d{8}\.\d{3}"
NO_VERDICT = "A past result, not a grade and not a statement about food safety today."


def day(ms) -> str | None:
    """The date as stored. The council saves local clock time as if it were UTC, so no conversion."""
    if ms is None:
        return None
    if isinstance(ms, bool) or not isinstance(ms, (int, float)):
        raise ValueError("expected a date in milliseconds")
    found = (arcgis.EPOCH + timedelta(milliseconds=ms)).date()
    if found > arcgis.now().date() + timedelta(days=1):
        raise ValueError(f"date {found} is in the future")
    return found.isoformat() if found.year > 1950 else None


def premise(feature) -> dict:
    row = feature["attributes"]
    account = arcgis.required(row["Account_Number"])
    if not re.fullmatch(ACCOUNT, account):
        raise ValueError("unexpected account number")
    return {"name": arcgis.required(row["Food_Premise_Name"]), "account_number": account,
            "registration": arcgis.text(row["Status"]), "premise_type": arcgis.text(row["Premise_Type"]),
            "audit_frequency": arcgis.text(row["Verification_Frequency_Description"])}


def action(feature) -> dict:
    row = feature["attributes"]
    code, result = arcgis.text(row["Action_Code"]), arcgis.text(row["Result_Code"])
    return {"account_number": arcgis.required(row["Food_Premise_Account_Number"]),
            "action": arcgis.text(row["Action_Description"]) or arcgis.required(row["Action_Code"]),
            "inspected_date": day(row["Inspected_Date"]), "completed_date": day(row["Completed_Date"]),
            "result": arcgis.text(row["Result_Description"]),
            "paperwork": code in PAPERWORK and result in CLOSED_ONLY,
            "no_outcome": code in PAPERWORK | {INTERVENTION} and result in CLOSED_ONLY}


def premises(where: str):
    layer = arcgis.open_layer(PREMISES, ITEMS[PREMISES], PREMISE_FIELDS)
    rows = arcgis.read(PREMISES, PREMISE_FIELDS, where=where, oid="FID", order="FID")
    records, skipped = arcgis.parse_each(rows.features, premise, oid="FID", names=("Food_Premise_Name", "Account_Number"))
    unique = {tuple(record.values()): record for record in records}
    return layer, list(unique.values()), skipped, rows


def actions(accounts):
    """Completed actions for these registrations, newest first, and undated ones last."""
    layer = arcgis.open_layer(ACTIONS, ITEMS[ACTIONS], ACTION_FIELDS)
    where = f"Food_Premise_Account_Number IN ({','.join(map(arcgis.quoted, accounts))}) AND Completed_Date IS NOT NULL"
    rows = arcgis.read(ACTIONS, ACTION_FIELDS, where=where, oid="FID", order="Completed_Date DESC,FID DESC")
    records, skipped = arcgis.parse_each(rows.features, action, oid="FID", names=("Food_Premise_Account_Number", "Action_Description"))
    return layer, sorted(records, key=lambda row: row["completed_date"] or "", reverse=True), skipped, rows


def shown(record) -> dict:
    return {key: value for key, value in record.items() if key not in ("paperwork", "no_outcome", "account_number")}


def answer(layers, reads, skipped, warnings, extra=None, **page) -> Answer:
    if any(row.get("inspected_date") and row.get("completed_date") and row["inspected_date"] > row["completed_date"]
           for result in page["results"] for row in (result, result.get("latest") or {})):
        warnings = [*warnings, "In some records the inspection date is after the completed date. Both are as published."]
    sources = [{"title": layer.name, "publisher": PUBLISHER, "source_url": layer.url, "checked": True,
                "latest_data": layer.edited.isoformat(timespec="seconds")} for layer in layers]
    return Answer(source_url=ACTIONS, publisher=PUBLISHER, licence=LICENCE, edited=min(layer.edited for layer in layers),
                  edited_means="last change to the council's tables", skipped=skipped, partial=any(row.partial for row in reads),
                  warnings=[*warnings, *(note for row in reads for note in row.warnings), NO_VERDICT],
                  extra={"sources": sources, "attribution_statement": STATEMENT, **(extra or {})}, **page)


def find(args) -> Answer:
    wanted = arcgis.words(args.name, "name")
    if max(map(len, wanted)) < 3:
        raise InputError("give at least one word of three letters or more")
    where = arcgis.like("Food_Premise_Name", wanted)
    if args.registration:
        where += f" AND Status = {arcgis.quoted(STATES[arcgis.pick(args.registration, STATES, 'registration')])}"
    layer, records, skipped, rows = premises(where)
    found = [record for record in records if arcgis.has_words(wanted, record["name"])]
    found.sort(key=lambda row: (row["registration"] != "Active", row["name"].casefold(), row["account_number"]))
    page = arcgis.cut(found, args)
    layers, reads, warnings = [layer], [rows], []
    if page["results"]:
        second, done, odd, more = actions([row["account_number"] for row in page["results"]])
        layers.append(second)
        reads.append(more)
        skipped += odd
        for row in page["results"]:
            row["latest"] = next((shown(entry) for entry in done if entry["account_number"] == row["account_number"]
                                  and not entry["no_outcome"]), None)
        edge = (arcgis.now().date() - timedelta(days=OLD_DAYS)).isoformat()
        if any(row["registration"] == "Active" and ((row["latest"] or {}).get("completed_date") or "") < edge for row in page["results"]):
            warnings.append("Some active registrations have no council audit in the past three years. Chains and others "
                            "may be audited by MPI or a private verifier, which this data does not show.")
        if len(found) > 1:
            warnings.append("More than one registration fits. Each has its own record, so check which business is meant.")
    elif not found:
        if not arcgis.count(PREMISES):
            raise SourceError("the council's table of premises is empty")
        kind = f" {args.registration.lower()}" if args.registration else ""
        warnings.append(f"No{kind} registration has that trading name. It may use another name, or be registered elsewhere.")
    return answer(layers, reads, skipped, warnings, **page)


def history(args) -> Answer:
    account = args.account.strip()
    if not re.fullmatch(ACCOUNT, account):
        raise InputError("give an account number from find, such as 272.1900.00001420.001")
    layer, known, skipped, rows = premises(f"Account_Number = {arcgis.quoted(account)}")
    if not known:
        if not arcgis.count(PREMISES):
            raise SourceError("the council's table of premises is empty")
        raise InputError(f"the council lists no registration {account}")
    second, done, odd, more = actions([account])
    kept = [shown(entry) for entry in done if args.all or not entry["paperwork"]]
    warnings = []
    if not kept:
        warnings.append("No completed inspection or audit is recorded for this registration.")
    if len(done) > len(kept):
        warnings.append(f"{len(done) - len(kept)} paperwork record(s) left out. Use --all to see them.")
    return answer([layer, second], [rows, more], skipped + odd, warnings, {"premises": known}, **arcgis.cut(kept, args))


def event(row) -> str:
    return (f"{row['action']} | inspected {row['inspected_date'] or 'date not recorded'} | "
            f"completed {row['completed_date'] or 'date not recorded'} | {row['result'] or 'no result recorded'}")


def line(row) -> str:
    if "account_number" not in row:
        return event(row)
    latest = event(row["latest"]) if row["latest"] else "no completed inspection or audit recorded"
    return (f"{row['name']} | {row['registration'] or 'registration not stated'} | {row['premise_type'] or 'type not stated'} | "
            f"{row['account_number']}\n  latest: {latest}")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("find", help="food businesses by trading name, with the latest result")
    one.add_argument("name", help="words in the trading name")
    one.add_argument("--registration", metavar="STATE", help="active, inactive or suspended")
    arcgis.add_paging(one, 10, 25)
    one.set_defaults(run=find)
    two = sub.add_parser("history", help="completed inspections and audits for one registration")
    two.add_argument("account", help="account_number from find")
    two.add_argument("--all", action="store_true", help="include paperwork such as applications")
    arcgis.add_paging(two, 20, 100)
    two.set_defaults(run=history)
    for command in (one, two):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (ACTIONS, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
