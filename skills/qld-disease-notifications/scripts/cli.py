#!/usr/bin/env python3
"""Read Queensland Health's weekly notifications table."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.health.qld.gov.au"
URL = "https://" + HOST + "/__data/assets/file/0027/628506/notifiable-cond-data.xml"
REPORT = "https://" + HOST + "/clinical-practice/guidelines-procedures/diseases-infection/surveillance/reports/notifiable/weekly"
OWNER = "The State of Queensland (Queensland Health)"
LICENCE = "© The State of Queensland (Queensland Health). CC BY-ND 4.0 unless otherwise indicated."
AEST = timezone(timedelta(hours=10))
# Unpaged export has no control totals. Stop for review on a roster change.
ROSTER = {"Statewide": (1, 86), "HHS": (15, 86), "PHU": (13, 78)}
WEEKS = ["TotalWeekCurrent", "TotalWeekMinus1", "TotalWeekMinus2", "TotalWeekMinus3"]
NOTE = ("Provisional notifications. Reporting delays and revisions apply. "
        "These counts do not measure prevalence. Reporting areas and coverage differ.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def key(label):
    return re.sub("[^a-z0-9]", "", label.casefold())


def labels(name):
    plain = name.rstrip("¹²³⁴⁵⁶⁷⁸⁹")
    names = {key(plain), key(plain.split("(")[0])}
    names.update(key(s) for s in re.findall(r"\(([A-Z]{2,})\)", plain))
    return names


def day(value):
    return datetime.strptime(value, "%Y-%m-%dT00:00:00").date()


def parse(data, today):
    root = ET.fromstring(data)
    if root.tag != "weeklyreportfile" or not len(root):
        raise ValueError("Missing weekly report")
    fields = ("SnapshotDate", "ReportingStartDate", "ReportingEndDate", "YearId")
    dates = [root[0].attrib[f] for f in fields]
    snapshot, start, end = map(day, dates[:3])
    if (end - start != timedelta(days=6) or end.year != int(dates[3])
            or not end <= snapshot <= today or (today - end).days > 16):
        raise ValueError("Stale, future or inconsistent weekly dates")
    areas = {}
    for item in root:
        row = item.attrib
        if item.tag != "reporting.WeeklyReport" or [row[f] for f in fields] != dates:
            raise ValueError("Unexpected row or mixed reporting periods")
        level, area = row["GeoGroupType"], row["GeoGroupValue"].strip()
        name = row["DiseaseName"].strip()
        if level not in ROSTER or not area or not name:
            raise ValueError("Missing or unexpected area or condition")
        conditions = areas.setdefault((level, area), {})
        if name in conditions or any(not row[k].isdecimal() for k in WEEKS + ["YTDCurrent"]):
            raise ValueError("Duplicate condition or missing notification count")
        conditions[name] = row
    if ("Statewide", "QLD") not in areas:
        raise ValueError("Missing Queensland total")
    for level, (expected, size) in ROSTER.items():
        groups = [c for (kind, _), c in areas.items() if kind == level]
        if len(groups) != expected or len(groups[0]) != size or any(c.keys() != groups[0].keys() for c in groups):
            raise ValueError("Incomplete or changed reporting roster for " + level)
    return areas, snapshot, start, end


def choose(areas, args):
    level, area = "Statewide", "QLD"
    if args.hhs is not None:
        level, area = "HHS", args.hhs
    elif args.phu is not None:
        level, area = "PHU", args.phu
    available = [a for kind, a in areas if kind == level]
    names = [a for a in available if key(a) == key(area)]
    if len(names) != 1:
        raise Invalid("Choose an exact " + level + " area from " + ", ".join(sorted(available)))
    conditions = areas[level, names[0]]
    selected = list(conditions)
    if args.condition is not None:
        term = key(args.condition)
        selected = [n for n in conditions if term and term in labels(n)]
        if len(selected) != 1:
            raise Invalid("Unknown or ambiguous condition for this area. Omit the condition to list reporting labels.")
    return level, names[0], conditions, selected


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("condition", nargs="?", help="Condition label, base name or acronym")
    geo = parser.add_mutually_exclusive_group()
    geo.add_argument("--hhs", help="Hospital and Health Service")
    geo.add_argument("--phu", help="Public Health Unit")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data, _, final = nzfetch.fetch_bytes(URL, timeout=18, max_bytes=6_000_000, allowed_hosts=[HOST])
        if final != URL:
            raise ValueError("Unexpected XML redirect")
        areas, snapshot, start, end = parse(data, datetime.now(AEST).date())
        level, name, conditions, selected = choose(areas, args)
        rows = []
        for label in selected:
            row = conditions[label]
            weeks = [dict(commencing=(start - timedelta(weeks=i)).isoformat(), notifications=int(row[k]))
                     for i, k in enumerate(WEEKS)]
            rows.append(dict(condition=label, area_type=level, area=name, weeks=weeks,
                             ytd_start=f"{end.year}-01-01", ytd_end=end.isoformat(),
                             ytd_notifications=int(row["YTDCurrent"])))
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=end.isoformat())
        meta.update(snapshot=snapshot.isoformat(), area_total=len(conditions), matches=len(rows),
                    paging_complete=True, report_url=REPORT, note=NOTE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, ET.ParseError, OverflowError) as exc:
        return error_envelope(6, f"Invalid weekly report: {exc}", provenance(URL, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, file=sys.stderr)
    else:
        print(LICENCE, URL, "retrieved", meta["retrieved_at"])
        print("Snapshot {snapshot} • {matches} of {area_total} conditions".format(**meta))
        print(NOTE, "Footnotes:", REPORT)
        for row in result["results"]:
            print("{area_type} {area} • {condition}".format(**row))
            for week in row["weeks"]:
                print("Week commencing {commencing} • {notifications} notifications".format(**week))
            print("{ytd_start} to {ytd_end} • {ytd_notifications} notifications".format(**row))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
