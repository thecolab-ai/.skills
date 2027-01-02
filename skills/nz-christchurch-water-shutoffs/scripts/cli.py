#!/usr/bin/env python3
"""List Christchurch City Council's planned and unplanned water shutoffs."""
from __future__ import annotations

import re
from datetime import datetime

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/WaterSupply/FeatureServer/3",
    page="https://www.arcgis.com/home/item.html?id=a61b72a1542e45fa9bdb678defa2d21d",
    publisher="Christchurch City Council", key="WaterShutOffID",
    columns={"shutoff_id": ("WaterShutOffID", "count"), "kind": ("IsPlanned", "text"),
             "request_status": ("RequestStatus", "text"), "application_status": ("ApplicationStatus", "text"),
             "work_status": ("WorkStatus", "text"), "planned_start": ("PlannedStartTime", "time"),
             "actual_start": ("ActualStartTime", "past_time"), "planned_finish": ("PlannedFinishTime", "time"),
             "actual_finish": ("ActualFinishTime", "past_time"),
             "properties_affected": ("NumberOfPropertiesAffected", "count"), "suburbs": ("LocationSuburb", "text"),
             "location": ("Location", "text"), "created": ("CreateDate", "past_time"), "last_edited": ("LastEditDate", "past_time")},
    required=("request_status", "application_status", "work_status"), changed="LastEditDate", stale_days=4)
NOTES = ("Jobs often stay on this list as Pending or Started after they are over, and it almost never records a finish. A passed "
         "finish time does not show that the water is back on, or that it is still off.",
         "The list may miss a new fault. To report no water, or to check a job, phone the council.")
WHEN = {"now": "within the published times", "later": "published start is still to come", "past": "published finish has passed",
        "unknown": "no usable times published"}


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--suburb", help='suburb, such as "Woolston" or "Mt Pleasant"')
    parser.add_argument("--when", choices=("now", "later", "past"), help="only shutoffs whose published times are now, later or past")
    parser.add_argument("--include-cancelled", action="store_true", help="also list cancelled and withdrawn shutoffs")
    parser.add_argument("--id", type=int, help="one shutoff by its council ID, whatever its status")
    gis.add_place(parser, radius=100)
    gis.add_paging(parser)
    return parser


def timing(row: dict, now: datetime) -> str:
    """Where the present moment falls against the published times. It says nothing about the pipes."""
    start, finish = (x and datetime.fromisoformat(x) for x in (row["actual_start"] or row["planned_start"], row["planned_finish"]))
    if row["actual_finish"] or (finish and finish < now):
        return "past"
    if start and start > now:
        return "later"
    return "now" if start and finish else "unknown"


def soonest(row: dict) -> tuple:
    """Now first, then the next to come, then the most recent past."""
    start = row["actual_start"] or row["planned_start"] or row["planned_finish"]
    seconds = datetime.fromisoformat(start).timestamp() if start else 0
    past = row["timing"] == "past"
    return ("now", "unknown", "later", "past").index(row["timing"]), row.get("distance_m", 0), -seconds if past else seconds


def dropped(row: dict) -> bool:
    return row["request_status"] == "Cancelled" or row["application_status"] == "Withdrawn"


def suburb_names(text: str | None) -> set:
    return {gis.fold(re.sub(r"^\s*mount\b", "Mt", s, flags=re.I)) for s in (text or "").split(",")} - {""}


def check_suburb(text: str, wanted: set, listed: set) -> None:
    """A real suburb without a shutoff is an empty answer. One the council does not know is an error."""
    if len(wanted) != 1:
        raise gis.InvalidInput("give one suburb")
    if wanted <= listed:
        return
    known = gis.distinct(gis.ADDRESSES, "LocalityName")
    if not wanted <= suburb_names(",".join(known)):
        raise gis.InvalidInput(f"unknown suburb {text!r}. The council's suburb names: {'; '.join(sorted(known))}")


def handle(args) -> dict:
    gis.check_paging(args)
    area = gis.where_from(args, max_radius=5000)
    if args.id is not None and (area or args.suburb or args.when):
        raise gis.InvalidInput("use --id on its own")
    if args.suburb is not None and area:
        raise gis.InvalidInput("use --suburb or a place, not both")
    found, extra, now = gis.read(LAYER, area=area), {}, gis.utcnow()
    rows, hidden = found.rows, []
    for row in rows:
        row["timing"] = timing(row, now)
        row["timing_means"] = WHEN[row["timing"]]
    if args.id is not None:
        rows = [r for r in rows if r["shutoff_id"] == args.id]
        if not rows:
            extra["no_match"] = "The council's list has no shutoff with that ID now. Jobs can drop off the list"
    elif not args.include_cancelled:
        hidden = [r for r in rows if dropped(r)]
        rows = [r for r in rows if not dropped(r)]
    if args.suburb is not None:
        wanted = suburb_names(args.suburb)
        check_suburb(args.suburb, wanted, set().union(*(suburb_names(r["suburbs"]) for r in found.rows)))
        blank = [r for r in rows if not r["suburbs"]]
        rows, hidden = ([r for r in some if wanted <= suburb_names(r["suburbs"])] for some in (rows, hidden))
        if blank:
            found.warnings.append(f"{len(blank)} shutoffs name no suburb and were left out, IDs: "
                                  + ", ".join(str(r["shutoff_id"]) for r in blank))
    if args.id is None and not args.include_cancelled:
        extra["cancelled_or_withdrawn_hidden"] = len(hidden)
    extra["by_timing"] = {k: sum(r["timing"] == k for r in rows) for k in WHEN}
    if args.when:
        rows = [r for r in rows if r["timing"] == args.when]
        if unknown := extra["by_timing"]["unknown"]:
            found.warnings.append(f"{unknown} matching shutoffs have no usable times and were left out")
    rows.sort(key=soonest)
    if not rows and args.id is None:
        extra["no_match"] = "The council lists no such shutoff. That does not prove that the water is on"
    return gis.answer(args, LAYER, found, rows, latest=gis.newest(LAYER), area=area, notes=NOTES, extra=extra)


def headline(row: dict) -> str:
    state = "Cancelled or withdrawn" if dropped(row) else f"{row['kind'] or 'Unlabelled'} shutoff"
    return f"{state}, {row['suburbs'] or 'suburb not recorded'}: {row['work_status']}, {row['timing_means']}"


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
