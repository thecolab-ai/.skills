#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-facilities."""
from __future__ import annotations

import html, re, unicodedata
import argparse
import csv
import io
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBActualFlowStorageLast31.CSV"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
KINDS = {"production": "PROD", "power": "BBGPG", "industrial": "BBLARGE", "lng": "LNGEXPORT"}
COLUMNS = {"GasDate", "FacilityName", "FacilityId", "FacilityType", "Demand", "Supply", "State", "LastUpdated",
           "TransferIn", "TransferOut", "HeldInStorage", "CushionGasStorage", "LocationName", "LocationId"}
NOTE = ("Reported facilities only. Coverage checked against IDs observed in the rolling file. "
        "Missing reports are unknown. Gas days follow the applicable contract or market rules. "
        "Updates use fixed AEST. LNG plant demand differs from export shipments.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def now():
    return datetime.now(AEST)


def parse(text, current):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    names = reader.fieldnames or []
    if not text.endswith("\n") or set(names) != COLUMNS or len(names) != len(COLUMNS):
        raise ValueError("Check file ending and column names")
    if len(text.splitlines()) == 1:
        return {}, {}, [], False
    roster, days, last_seen = {}, {}, {}
    skipped, sources = [], {}
    for row in reader:
        source = f"line {reader.line_num} facility {row['FacilityId'] or '?'} day {row['GasDate'] or '?'}"
        try:
            if None in row or None in row.values():
                raise ValueError("Wrong number of CSV fields")
            if any("\ufffd" in value for value in row.values()):
                raise ValueError("Unreadable CSV field")
            kind = row["FacilityType"]
            if kind in {"PIPE", "COMPRESSOR", "STOR"}:
                continue
            key = row["FacilityId"]
            name, state = row["FacilityName"].strip(), row["State"]
            if (kind not in KINDS.values() or not key.isdigit() or not name
                    or state not in {"NSW", "VIC", "QLD", "SA", "TAS", "NT", "ACT"}):
                raise ValueError("Unknown type, ID, name or state")
            info = dict(facility_id=key, facility=name, state=state, facility_type=kind,
                        location=row["LocationName"].strip() or None, location_id=row["LocationId"].strip() or None)
            if len(row["GasDate"]) != 10 or len(row["LastUpdated"]) != 19:
                raise ValueError("Incomplete date or submission time")
            day = datetime.strptime(row["GasDate"], "%Y/%m/%d").date()
            if day >= current.date():
                raise ValueError("Gas day has not finished")
            update = datetime.strptime(row["LastUpdated"], "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
            if update > current + timedelta(minutes=5) or update.date() < day:
                raise ValueError("Impossible submission time")
            value = row["Supply" if kind == "PROD" else "Demand"]
            if value and not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,3})?", value):
                raise ValueError("Invalid TJ quantity")
            if key in roster and any(roster[key][k] != info[k] for k in ("facility", "state", "facility_type")):
                raise ValueError("Facility identity changed during reporting period")
            if key not in last_seen or day > last_seen[key]:
                roster[key], last_seen[key] = info, day
            records = days.setdefault(day.isoformat(), {})
            report = dict(info, gas_day=day.isoformat(), quantity_tj=value or None, updated_at=update.isoformat())
            if key in records:
                if records[key] is not None and records[key] != report:
                    skipped.append(sources[day, key] + " (Conflicting facility day)")
                    records[key] = None
                raise ValueError("Duplicate facility day")
            records[key] = report
            sources[day, key] = source
        except ValueError as exc:
            skipped.append(f"{source} ({exc})")
    yesterday = current.date() - timedelta(days=1)
    earliest = yesterday if current.hour >= 14 else yesterday - timedelta(days=1)
    if (len(days) < 2 or max(days) > yesterday.isoformat()
            or {r["facility_type"] for r in roster.values()} != set(KINDS.values())):
        raise ValueError("Empty, incomplete or future gas report")
    return roster, days, skipped, max(days) < earliest.isoformat()


def select(args, roster, days, skipped, stale):
    if not days:
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(total=0, matched=0, returned=0, gas_day=None, first_day=None, group=args.group,
                    measure="Supply" if args.group == "production" else "Demand", units="TJ",
                    partial=True, skipped=[], missing_or_incomplete=[], paging_complete=True,
                    note="No facility reports listed. Coverage and quantities unknown. " + NOTE)
        return result_envelope([], meta)
    day = args.day or max(days)
    if day not in days:
        if min(days) <= day <= max(days):
            raise ValueError("No report for the requested day")
        raise InputError(f"Choose a gas day between {min(days)} and {max(days)}")
    relevant = [r for r in roster.values() if r["facility_type"] == KINDS[args.group]]
    sites = [r for r in relevant if not args.state or args.state == r["state"]]
    if args.location is not None:
        location = plain(args.location)
        # A facility can report different locations over the rolling window.
        # Keep the file dates for fallback warnings, but only use matching readings.
        days = {d: {key: row for key, row in records.items()
                    if row and location in (row["location_id"], plain(row["location"]))}
                for d, records in days.items()}
        observed = {key: row for d in sorted(days) for key, row in days[d].items()}
        sites = [{k: observed[r["facility_id"]][k] for k in r}
                 for r in sites if r["facility_id"] in observed]
    if args.facility is not None:
        term = plain(args.facility)
        sites = [r for r in sites if term in (r["facility_id"], plain(r["facility"]))]
        if len(sites) > 1:
            raise InputError("Ambiguous facility name. Specify the facility ID.")
    if not sites and skipped:
        raise ValueError("No verified match in incomplete file")
    if not sites:
        raise InputError("Unknown selection. Omit filters to list facilities in this group.")
    note = NOTE
    if stale:
        note += " Stale file. Recent reports may be missing."
    if skipped:
        note += f" Partial file. Reports skipped: {len(skipped)}. " + " | ".join(skipped)
    if args.day is None:
        day = next((d for d in sorted(days, reverse=True)
                    if any((days[d].get(s["facility_id"]) or {}).get("quantity_tj") is not None
                           for s in sites)), day)
        if day < max(days):
            note += (f" Newer provisional gas day {max(days)} has no quantities for this selection."
                     f" Showing {day}, which may be stale.")
    selected, missing = [], []
    for site in sites:
        row = days[day].get(site["facility_id"])
        if not row or row["quantity_tj"] is None:
            missing.append(site)
        else:
            selected.append(row)
    if not selected:
        raise ValueError(f"No reported quantity for selection on {day}. Value unknown.")
    selected.sort(key=lambda r: (-Decimal(r["quantity_tj"]), r["facility"]))
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=max(days))
    meta.update(total=len(relevant), matched=len(sites), returned=len(selected), gas_day=day,
                first_day=min(days), measure="Supply" if args.group == "production" else "Demand",
                units="TJ", group=args.group, partial=bool(missing or skipped), skipped=skipped, missing_or_incomplete=missing,
                paging_complete=True, note=note)
    return result_envelope(selected, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=KINDS)
    parser.add_argument("--facility", help="Exact name or ID within group")
    parser.add_argument("--location", help="Exact Gas Bulletin Board location name or ID")
    parser.add_argument("--state", type=str.upper, choices=["NSW", "VIC", "QLD", "SA", "TAS", "NT", "ACT"])
    parser.add_argument("--day", help="Reported gas day YYYY-MM-DD, default latest reported for this selection")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.location is not None and not plain(args.location):
            raise InputError("Supply a location name or ID")
        if args.facility is not None and not plain(args.facility):
            raise InputError("Supply a facility name or ID")
        if args.day is not None:
            try:
                if datetime.strptime(args.day, "%Y-%m-%d").date().isoformat() != args.day:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --day YYYY-MM-DD")
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=15, max_bytes=2_000_000,
                                             allowed_hosts={"nemweb.com.au"})
        if final != SOURCE_URL:
            raise ValueError("Unexpected report redirect")
        text = body.decode("utf-8-sig", "replace")
        return select(args, *parse(text, now()))
    except (InputError, nzfetch.FetchError, ValueError, OverflowError, csv.Error) as exc:
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        if isinstance(exc, nzfetch.FetchError):
            return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                                  f"network error: {exc}", meta, retry_after=exc.retry_after)
        return error_envelope(2 if isinstance(exc, InputError) else 6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print("AEMO", m["group"], m["measure"], "| gas day", m["gas_day"],
              "| reported", m["returned"], "of", m["matched"], "selected from", m["total"])
        print(m["note"])
        for site in m["missing_or_incomplete"]:
            print("Partial | unknown TJ", site["facility"], site["facility_id"], site["state"])
        for row in data["results"]:
            print(row["facility"], row["facility_id"], row["state"], "|", row["location"] or "unknown",
                  row["location_id"] or "-", "|", row["quantity_tj"],
                  "TJ | submitted", row["updated_at"])
        print("Actual Flow And Storage Last 31", SOURCE_URL, "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
