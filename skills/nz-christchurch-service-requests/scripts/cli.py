#!/usr/bin/env python3
"""Find problems already reported to Christchurch City Council through Snap Send Solve, near a place or by type."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Communication/FeatureServer/0",
    page="https://www.arcgis.com/home/item.html?id=e25b0d8962f74c39be142f9546eaff77",
    publisher="Christchurch City Council", key="drvSnapSendSolveID",
    # The layer also holds addresses, notes, photographs and exact coordinates. They are never requested.
    columns={"reported": ("ReportDateNZST", "past_time"), "incident_type": ("IncidentType", "text"),
             "report_id": ("ReportID", "count")},
    required=("reported", "incident_type"), changed="ReportDateNZST", changed_means="newest report in the layer",
    stale_days=3)
NOTES = ("A report shows that someone told the council. The source has no repair or closing status, so an old report may be "
         "fixed and a new one may not be.",
         "Covers reports made in the Snap Send Solve app only, not phone calls, emails or the council's own web form. "
         "No report here does not mean that nobody has told the council.")


def day(text: str) -> date:
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text)
    except ValueError:
        pass
    raise gis.InvalidInput(f"{text!r} is not a date. Use YYYY-MM-DD")


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("reports", "list reports, newest first"), ("counts", "count reports by type")):
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--type", help='incident type or part of one, such as "water leak" or "rubbish"')
        command.add_argument("--days", type=int, help="reports made in the last this many days (default 30)")
        command.add_argument("--since", help="first New Zealand date, YYYY-MM-DD")
        command.add_argument("--until", help="last New Zealand date, YYYY-MM-DD")
        gis.add_place(command, radius=300, geo=False)
        gis.add_paging(command, limit=20 if name == "reports" else 100)
    return parser


def period(args) -> tuple[date, date | None]:
    today = gis.utcnow().astimezone(gis.NZ).date()
    if args.days is not None and (args.since or args.until):
        raise gis.InvalidInput("use --days, or --since and --until")
    if args.days is not None and not 1 <= args.days <= 5000:
        raise gis.InvalidInput("--days must be 1 to 5000")
    until = day(args.until) if args.until else None
    since = day(args.since) if args.since else (until or today) - timedelta(days=(args.days or 30) - 1)
    if since > today or (until and until < since):
        raise gis.InvalidInput("the dates must run forwards and start no later than today")
    return since, until


def handle(args) -> dict:
    offset = gis.check_paging(args)
    since, until = period(args)
    area = gis.where_from(args, min_radius=100)
    where = [f"ReportDateNZST >= TIMESTAMP '{since} 00:00:00'"]
    if until:
        where.append(f"ReportDateNZST < TIMESTAMP '{until + timedelta(days=1)} 00:00:00'")
    extra = {"reported_from": since.isoformat(), "reported_to": until.isoformat() if until else "now"}
    if args.type:
        names = gis.distinct(LAYER.url, "IncidentType")
        if gis.fold(args.type) == "graffiti":
            # The council replaced this label with separate types for each surface.
            types = sorted(t for t in names if gis.fold(t) == "graffiti" or gis.fold(t).startswith("graffiti on "))
            if not types:
                raise gis.InvalidInput("No graffiti types are published")
        else:
            # Even punctuation can distinguish published labels, e.g. Sewer - General.
            exact = [t for t in names if t.strip().casefold() == args.type.strip().casefold()]
            types = exact or gis.choose(args.type, names, "incident type")
        where.append(f"IncidentType IN ({', '.join(map(gis.quoted, types))})")
        extra["incident_types_matched"] = [t.strip() for t in types]
    where = " AND ".join(where)
    if args.command == "reports":
        if area:
            found, total = gis.read(LAYER, where=where, area=area, shapes=False), None
            found.rows.sort(key=lambda r: r["reported"], reverse=True)
        else:
            found = gis.read_page(LAYER, where=where, order="ReportDateNZST DESC", limit=args.limit, offset=offset, shapes=False)
            total = found.total
        return gis.answer(args, LAYER, found, found.rows, total=total, latest=gis.newest(LAYER), area=area,
                          notes=NOTES, extra=extra)
    found = counted(where, area)
    extra["reports_counted"] = sum(r["reports"] for r in found.rows)
    return gis.answer(args, LAYER, found, found.rows, latest=gis.newest(LAYER), area=area, notes=NOTES, extra=extra)


def counted(where: str, area) -> gis.Found:
    base = {"where": where, **(area.params if area else {})}
    # Counts only: dates in this service's statistics come back 12 or 13 hours out.
    statistics = [{"statisticType": "count", "onStatisticField": LAYER.key, "outStatisticFieldName": "reports"}]
    data, address = gis.call(LAYER.url, {**base, "outStatistics": json.dumps(statistics), "groupByFieldsForStatistics": "IncidentType"})
    if data.get("exceededTransferLimit"):
        raise ValueError("the source cut the list of types short")
    rows, total = [], 0
    for record in gis.features_of(data, {"IncidentType", "reports"}):
        values = record["attributes"]
        total += gis.value(values["reports"], "count") or 0
        rows.append({"incident_type": gis.value(values["IncidentType"], "text") or "(no type given)",
                     "reports": gis.value(values["reports"], "count")})
    check = gis.call(LAYER.url, {**base, "returnCountOnly": "true"})[0].get("count")
    if type(check) is not int or check != total:
        raise ValueError(f"the counts by type add to {total} but the source counts {check} reports")
    return gis.Found(sorted(rows, key=lambda r: (-r["reports"], r["incident_type"])), address, len(rows))


def headline(row: dict) -> str:
    return f"{row['incident_type']}: " + (f"{row['reports']} reports" if "reports" in row else f"reported {spoken(row['reported'])}")


def spoken(stamp: str) -> str:
    return datetime.fromisoformat(stamp).strftime("%a %d %b %Y, %H:%M NZ time")


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
