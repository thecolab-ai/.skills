#!/usr/bin/env python3
"""Find Christchurch City Council capital projects with their phase, budget band and estimated dates."""
from __future__ import annotations

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Regulatory/FeatureServer/10",
    page="https://www.arcgis.com/home/item.html?id=d91b1185d8274e17b081686540e7185e",
    publisher="Christchurch City Council", key="drvCapitalProgrammeProjectID",
    columns={"project": ("Project", "count"), "title": ("DisplayTitle", "text"), "phase": ("DisplayPhase", "text"),
             "budget_band": ("Budget", "text"), "estimated_start": ("EstimatedStart", "day"),
             "estimated_finish": ("EstimatedFinish", "day"), "activity": ("Activity", "text"),
             "description": ("Comment", "text")},
    required=("project", "title", "phase"))
NOTES = ("The source publishes no edit date, so how current each phase and estimate is cannot be shown.",
         "Budgets are broad bands and dates are estimates. Each project is one approximate point, even when the work covers many streets.")
ENDING = ("Close", "Closed")


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--search", help='words that must all be in the title or description, such as "cycleway heathcote"')
    parser.add_argument("--project", type=int, help="the council's project number")
    parser.add_argument("--activity", help='council activity or part of one, such as "Transport", "Water Supply" or "Parks"')
    parser.add_argument("--phase", help='published phase or part of one, such as "Construction", "Design", "Close" or "Closed"')
    parser.add_argument("--hide-closed", action="store_true", help="leave out the phases Close and Closed")
    gis.add_place(parser, radius=1000)
    gis.add_paging(parser)
    return parser


def activities(wanted: str) -> list[str]:
    """Every published activity that contains the words. The source spells some of them two ways."""
    names = gis.distinct(LAYER.url, "Activity")
    plain = {name: gis.fold(name.replace("&", " and ")) for name in names}
    words = gis.fold(wanted.replace("&", " and "))
    return sorted(n for n in names if words and words in plain[n]) or gis.choose(wanted, names, "activity")


def handle(args) -> dict:
    gis.check_paging(args)
    area = gis.where_from(args, max_radius=10_000)
    words = gis.fold(args.search).split()
    if args.search is not None and not words:
        raise gis.InvalidInput("--search needs letters or numbers")
    extra = {}
    if args.activity is not None:
        extra["activities_matched"] = activities(args.activity)
    if args.phase is not None:
        extra["phases_matched"] = gis.choose(args.phase, gis.distinct(LAYER.url, "DisplayPhase"), "phase")
        if args.hide_closed and set(extra["phases_matched"]) <= set(ENDING):
            raise gis.InvalidInput("--hide-closed leaves nothing of that phase")
    asked = [f"Project = {args.project}"] if args.project is not None else []
    if args.phase is not None:
        asked.append(f"DisplayPhase IN ({','.join(map(gis.quoted, extra['phases_matched']))})")
    found = gis.read(LAYER, where=" AND ".join(asked) or "1=1", area=area)
    rows = found.rows
    for row in rows:
        if row["description"] == "N/A":
            row["description"] = None
    today = gis.utcnow().astimezone(gis.NZ).date().isoformat()
    if args.project is not None:
        rows = [r for r in rows if r["project"] == args.project]
    if words:
        rows = [r for r in rows if all(w in gis.fold(f"{r['title']} {r['description'] or ''}") for w in words)]
    if args.activity is not None:
        blank = [r for r in rows if r["activity"] is None]
        rows = [r for r in rows if r["activity"] in extra["activities_matched"]]
        if blank:
            found.warnings.append(f"{len(blank)} matching projects name no activity and were left out")
    if args.phase is not None:
        rows = [r for r in rows if r["phase"] in {p.strip() for p in extra["phases_matched"]}]
    if args.hide_closed:
        rows = [r for r in rows if r["phase"] not in ENDING]
    for row in rows:
        if row["phase"] not in ENDING and row["estimated_finish"] and row["estimated_finish"] < today:
            row["estimate_passed"] = "The estimated finish has passed and the project is not listed as closed"
    extra["by_phase"] = {p: sum(r["phase"] == p for r in rows) for p in sorted({r["phase"] for r in rows})}

    def rank(row):
        in_title = sum(w in gis.fold(row["title"]) for w in words)
        return -in_title, row["phase"] in ENDING, row.get("distance_m", 0), row["estimated_finish"] or "9999", row["project"]

    rows.sort(key=rank)
    if not rows:
        extra["no_match"] = ("The council's list has no such project matching these filters. Small works, maintenance and other agencies' projects are not on it, "
                             "and titles often use abbreviations")
    return gis.answer(args, LAYER, found, rows, area=area, notes=NOTES, extra=extra)


def headline(row: dict) -> str:
    return f"{row['title']} (project {row['project']}): {row['phase']}"


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
