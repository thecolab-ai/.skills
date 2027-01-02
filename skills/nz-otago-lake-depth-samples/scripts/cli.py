#!/usr/bin/env python3
"""Read Otago Regional Council lab samples from different depths in Otago lakes."""
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from answer import Invalid, Parser, choose, day, main as run, need, nzfetch, page, positive, skips

HOST = "envdata.orc.govt.nz"
PORTAL = "https://envdata.orc.govt.nz/AQWebPortal"
SITES = PORTAL + "/Data/Data_List"
SERIES = PORTAL + "/Data/DataSets?locationid="
UNITS = PORTAL + "/Export/DatasetCalculations?datasetId="
EXPORT = PORTAL + "/Export/BulkExportJsonFile"
SOURCE = {
    "source_url": PORTAL,
    "publisher": "Otago Regional Council",
    "licence": "© Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement: "
               "https://www.orc.govt.nz/privacy-and-tscs",
}
LAYERS = {"EPI": "EPI (upper layer)", "HYP": "HYP (deep layer)", "10m": "10 m"}
SITE = re.compile(r"Lake (\w+)\b.* (EPI|HYP|10m)")
UNIT_IDS = {"Ammoniacal Nitrogen": 38, "Dissolved Reactive Phosphorus": 38, "Nitrate Nitrogen": 38, "pH": 276, "E-Coli MPN": 275}
UNIT_TEXT = {"g/m^3": "g/m³", "s.u.": "pH units", "MPN/100ml": "MPN/100 mL"}
MOST_SERIES = 20  # the portal silently leaves out any series after the twentieth
NZST = timezone(timedelta(hours=12))


def fetch(url, form=None):
    sent = {}
    if form is not None:
        sent = {"data": urlencode(form).encode(), "headers": {"Content-Type": "application/x-www-form-urlencoded", "X-Requested-With": "XMLHttpRequest"}}
    text = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=45, **sent)
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError("the portal did not answer with JSON") from None


def lake_sites():
    data = fetch(SITES, {"page": 1, "pageSize": 5000})
    need(isinstance(data, dict) and data.get("Data") and data.get("Total") == len(data["Data"]), "the list of monitoring sites is missing or cut short")
    rows = []
    for item in data["Data"]:
        found = SITE.fullmatch(" ".join(str(item.get("Location")).split()))
        if found:
            rows.append({"lake": found[1], "site": found[0], "site_code": item["LocationIdentifier"], "layer": LAYERS[found[2]], "id": item["LocationId"]})
    need(rows, "no lake depth sites are listed")
    return sorted(rows, key=lambda row: (row["site"], row["site_code"]))


def pick(sites, args):
    """The sites the question names. Nothing in common between the filters is a question that cannot be answered."""
    if args.lake:
        wanted = re.sub(r"(?i)^\s*lake\s+", "", args.lake)
        lakes = choose(wanted, [row["lake"] for row in sites], "Lake")
        sites = [row for row in sites if row["lake"] in lakes]
    if getattr(args, "site", None):
        coded = [row for row in sites if row["site_code"].casefold() == args.site.strip().casefold()]
        names = [] if coded else choose(args.site, [row["site"] for row in sites], "Site")
        sites = coded or [row for row in sites if row["site"] in names]
    if args.layer:
        kept = [row for row in sites if row["layer"] == LAYERS[args.layer]]
        if not kept:
            raise Invalid(f"No {args.layer} samples there. Sites: {'; '.join(row['site'] for row in sites)}")
        sites = kept
    return sites


def series(sites, measure):
    """Every lab series at these sites, with the time of its first and last released sample. One that cannot be used is named."""
    rows, other, skipped = [], [], []
    for site in sites:
        listed = fetch(SERIES + str(site["id"]))
        need(isinstance(listed, list), f"the series for {site['site']} are not a list")
        if not listed:
            skipped.append({"record": site["site"], "reason": "the portal lists no series for this site"})
        for item in listed:
            need(item["LocationIdentifier"] == site["site_code"], f"the series listed for {site['site']} belong to another site")
            if item["Id"] != "LabData":
                other.append(item["DisplayText"])
                continue
            rows.append({**site, "measure": item["ParameterName"], "dataset": item["DisplayText"], "number": item["IDNumber"],
                         "first": item["StartTime"], "last": item["EndTime"]})
    need(rows, "no lab series are listed")
    if measure:
        names = choose(measure, [row["measure"] for row in rows], "Measure")
        rows = [row for row in rows if row["measure"] in names]
    good = []
    for row in rows:
        try:
            need(row["first"] and row["last"], "the portal gives no sample dates for this series")
            good.append({**row, "unit": unit_id(row)})
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append({"record": row["dataset"], "reason": str(exc) if isinstance(exc, ValueError) else "its unit could not be read"})
    need(good, f"no lab series could be used, first: {skipped[0]['reason'] if skipped else 'none listed'}")
    return good, other, skipped


def unit_id(row):
    if row["measure"] in UNIT_IDS:
        return UNIT_IDS[row["measure"]]
    choices = [item["UnitId"] for item in fetch(UNITS + str(row["number"]))["Calculations"] if item["Points"] and item["Default"]]
    need(len(choices) == 1, f"no single unit is given for {row['dataset']}")
    return choices[0]


def export(rows, start, end):
    """The published points of each series between two NZST times, and the portal's own warning."""
    points, units, said = [], {}, []
    for spot in range(0, len(rows), MOST_SERIES):
        batch = rows[spot:spot + MOST_SERIES]
        form = {"DateRange": "Custom", "StartTime": start, "EndTime": end, "TimeZone": 12, "Calendar": "CALENDARYEAR", "Interval": "PointsAsRecorded",
                "Step": 1, "ExportFormat": "json", "TimeAligned": "True", "RoundData": "False", "IncludeGradeCodes": "True",
                "IncludeApprovalLevels": "True", "IncludeQualifiers": "True", "IncludeInterpolationTypes": "True", "IncludeNotes": "True"}
        for number, row in enumerate(batch):
            form.update({f"Datasets[{number}].DatasetName": row["dataset"], f"Datasets[{number}].Calculation": "Instantaneous", f"Datasets[{number}].UnitId": row["unit"]})
        data = fetch(EXPORT, form)
        need(isinstance(data, dict) and isinstance(data.get("Rows"), list) and data.get("NumRows") == len(data["Rows"]), "the export is missing or cut short")
        units.update({item["Identifier"]: item["Unit"] for item in data["Datasets"]})
        for warning in data.get("Disclaimers") or []:
            if warning not in said:
                said.append(warning)
        points += [(entry["Timestamp"], point) for entry in data["Rows"] for point in entry["Points"]]
    return points, units, said


def samples(rows, points, units, first=None, last=None):
    """One record per published value. A series the portal left out and a value it could not give are named."""
    known, found, skipped = {row["dataset"]: row for row in rows}, [], []
    for name in known:
        if name not in units:
            skipped.append({"record": name, "reason": "the portal left this series out of its answer"})
    for stamp, point in points:
        value = point["Value"]
        if value is None and point["GradeCode"] is None and point["ApprovalLevel"] is None:
            continue  # another series was sampled at this time
        row = known[point["Dataset"]]
        when = datetime.fromisoformat(stamp)
        need(when.utcoffset() == timedelta(hours=12), "sample times are no longer in NZST")
        if first and not first <= when.date() <= last:
            continue
        if type(value) not in (int, float) or value != value or value < 0:
            skipped.append({"record": f"{row['dataset']} {stamp}", "reason": f"published value {value!r} is not a measurement"})
            continue
        unit = units[row["dataset"]]
        found.append({"lake": row["lake"], "site": row["site"], "site_code": row["site_code"], "layer": row["layer"], "measure": row["measure"],
                      "value": value, "unit": UNIT_TEXT.get(unit, unit), "sampled_at": stamp, "approval": point["ApprovalName"], "grade": point["GradeName"],
                      "qualifiers": point["Qualifiers"], "source_notes": point["Notes"], "dataset": row["dataset"]})
    return found, skipped


def work(args):
    sites = pick(lake_sites(), args)
    if args.command == "sites":
        return [{key: value for key, value in row.items() if key != "id"} for row in sites], {"matched": len(sites), "returned": len(sites), "truncated": False}
    today = datetime.now(NZST).date()
    first, last = None, None
    if args.command == "samples":
        last = args.end or today
        first = args.start or last - timedelta(days=365)
        if first > last:
            raise Invalid("--from is after --to")
        if first > today:
            raise Invalid("--from is in the future")
    rows, other, unused = series(sites, args.measure)
    notes = []
    if args.command == "latest":
        start, end = min(row["last"] for row in rows), max(row["last"] for row in rows)
        start, end = (datetime.fromisoformat(value) for value in (start, end))
        points, units, said = export(rows, f"{start:%Y-%m-%d} 00:00", f"{end + timedelta(days=1):%Y-%m-%d} 00:00")
        found, skipped = samples(rows, points, units)
        newest = {}
        for row in sorted(found, key=lambda row: row["sampled_at"]):
            newest[row["dataset"]] = row
        for row in rows:
            got = newest.get(row["dataset"])
            if got is None and row["dataset"] in units:
                skipped.append({"record": row["dataset"], "reason": f"no value came back for its last sample, listed as {row['last']} NZST"})
            elif got and not got["sampled_at"].startswith(row["last"]):
                notes.append(f"{row['dataset']}: the portal lists a later sample at {row['last']} NZST but did not give its value.")
        found = [newest[row["dataset"]] for row in rows if row["dataset"] in newest]
        old = [f"{row['measure']} at {row['site']} ({row['sampled_at'][:10]})" for row in found if (today - date.fromisoformat(row["sampled_at"][:10])).days > 365]
        if old:
            notes.append(f"More than a year old: {'; '.join(old)}.")
        shown, counts = page(found, None)
    else:
        points, units, said = export(rows, f"{first} 00:00", f"{last + timedelta(days=1)} 00:00")
        found, skipped = samples(rows, points, units, first, last)
        found.sort(key=lambda row: (row["site"], row["measure"]))
        found.sort(key=lambda row: row["sampled_at"], reverse=True)
        shown, counts = page(found, args.limit)
        if not found:
            notes.append(f"No released samples from {first} to {last}. These series run from {min(row['first'] for row in rows)[:10]} to {max(row['last'] for row in rows)[:10]}.")
        counts.update(period_from=first.isoformat(), period_to=last.isoformat())
    if any(row["value"] == 0 for row in shown):
        notes.append("A value of 0 is what the council published. It does not say whether that means below the detection limit.")
    if other:
        notes.append(f"Series that are not lab samples are left out: {'; '.join(other)}.")
    return shown, {"latest_data": max((row["sampled_at"] for row in found), default=max(row["last"] for row in rows) + "+12:00"),
                   "time_zone": "NZST (UTC+12) all year, as published", "council_statements": said, **counts, **skips(unused + skipped), "notes": notes}


def line(row):
    if "value" not in row:
        return f"{row['site']} ({row['site_code']}): {row['layer']}"
    extra = "".join(f", {label} {row[key]}" for key, label in (("qualifiers", "qualifiers"), ("source_notes", "notes")) if row[key])
    return f"{row['sampled_at'][:16].replace('T', ' ')} NZST  {row['site']} [{row['layer']}]  {row['measure']} {row['value']} {row['unit']} (approval {row['approval']}, grade {row['grade']}{extra})"


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    places = sub.add_parser("sites", help="lake sites and the layer each one samples")
    places.add_argument("--lake", help="lake name, such as Hayes or Wanaka")
    latest = sub.add_parser("latest", help="the newest released sample for each measure")
    past = sub.add_parser("samples", help="every released sample in a period, newest first")
    for command in (latest, past):
        where = command.add_mutually_exclusive_group(required=True)
        where.add_argument("--lake", help="lake name, such as Hayes or Wanaka")
        where.add_argument("--site", help="site code or part of a site name from the sites command")
        command.add_argument("--measure", help="part of a measure name, such as nitrate, ammoniacal, phosphorus or pH")
    past.add_argument("--from", dest="start", type=day, help="first NZST date, YYYY-MM-DD (default one year before the last)")
    past.add_argument("--to", dest="end", type=day, help="last NZST date, YYYY-MM-DD (default today)")
    past.add_argument("--limit", type=positive, default=100, help="most samples to show (default 100)")
    for command in (places, latest, past):
        command.add_argument("--layer", choices=list(LAYERS), help="EPI is the upper layer, HYP the deep layer")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
