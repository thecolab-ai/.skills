#!/usr/bin/env python3
"""Main benefits granted and cancelled by MSD, and why they were cancelled. Counts of events, not people."""
from __future__ import annotations

import re
from typing import Any

import msd_files as files
import msd_workbook as mw
import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-msd-benefit-flows"
ALL = "All main benefits"
NOTICE = ("Counts of grants and cancellations, not of people: one person can have several. Working age (18-64). A transfer between benefits "
          "can be both a cancellation and a grant. MSD rounds counts to base 3.")
KAPITI = ("Kāpiti moved from the Central to the Wellington Work and Income region from the March 2024 quarter. "
          "Earlier quarters were not changed, so the two are not comparable across that date")
ETHNICITY = "Ethnicity is total response: a person counts in every group they identify with, so groups add to more than the total"
FLOWS = {"grants": ["grants"], "cancels": ["cancels"], "both": ["grants", "cancels"]}
GROUPS = {"gender": "Gender", "age": "Age group", "ethnicity": "Ethnic group"}
TITLES = {
    ("grants", "benefit"): r"^grants by benefit type", ("cancels", "benefit"): r"^cancels by benefit type",
    ("grants", "region"): r"^grants by work and income region", ("cancels", "region"): r"^cancels by work and income region",
    ("grants", "people"): r"^benefits granted by recipient characteristics", ("cancels", "people"): r"^benefits cancelled by recipient characteristics",
    ("cancels", "reason"): r"^cancellation reasons all main benefits", ("cancels", "benefit-reason"): r"^benefits cancelled by cancellation reason",
}


class Quarterly:
    """The quarterly grants and cancellations workbook. A table is read only when it is asked for."""

    def __init__(self) -> None:
        self.release = files.newest(files.QUARTERLY, "grants-and-cancels-tables")
        self.notes: list[str] = []
        self._tables: list[mw.Table] | None = None

    def table(self, flow: str, kind: str) -> mw.Table:
        if self._tables is None:
            self._tables = [t for sheet in self.release.book.paths for t in self.release.tables(sheet)]
        return files.table(self._tables, TITLES[flow, kind])

    def answer(self, rows: list[dict[str, Any]], warnings: list[str] | None = None, **extra: Any) -> Answer:
        return answer(self.release, rows, (warnings or []) + self.notes, len(self.notes), files.QUARTERLY, 6, **extra)


def answer(release: files.Release, rows: list[dict[str, Any]], warnings: list[str], skipped: int, index: str, months: int, **extra: Any) -> Answer:
    return Answer(rows, source_url=release.url, latest_data=files.words(release.period), warnings=files.stale(release.period, months) + warnings,
                  skipped=skipped, index_url=index, notice=NOTICE, unit="events", **extra)


def benefit(asked: str | None, choices: list[str]) -> str | None:
    if asked is None:
        return None
    if base.plain(asked) in ("all", "total", "all main benefits"):
        return "Total"
    return base.pick({"js": "Jobseeker Support", "sps": "Sole Parent Support", "slp": "Supported Living Payment"}.get(base.plain(asked), asked),
                     [c for c in choices if c != "Total"], "benefit")


def series(source: Quarterly, args: Any, kind: str, field: str, wanted: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """Rows from the five-year tables, one for each quarter and label, with a column for each flow asked for."""
    tables = {flow: source.table(flow, kind) for flow in FLOWS[args.flow]}
    first = next(iter(tables.values()))
    labels = [r.label for r in first.rows]
    if any([r.label for r in t.rows] != labels or t.columns != first.columns for t in tables.values()):
        raise SkillError(6, "The grants and cancellations tables no longer list the same rows and quarters")
    chosen = wanted(labels)
    periods = files.choose(args.quarter, args.trend, first.columns, "quarter")
    rows = []
    for period in periods:
        for label in chosen:
            row = {field: ALL if label == "Total" and field == "benefit" else label, "quarter": files.words(period), "quarter_end": files.end(period)}
            for flow, found in tables.items():
                row |= files.number(found.find(label).cells[period], flow, f"{label}, {flow}, {files.words(period)}", source.notes)
            rows.append(row)
    return rows, periods


def quarterly(args: Any) -> Answer:
    source = Quarterly()
    rows, _ = series(source, args, "benefit", "benefit", lambda labels: [benefit(args.benefit, labels)] if args.benefit else labels)
    return source.answer(rows)


def regions(args: Any) -> Answer:
    source = Quarterly()
    names: list[str] = []

    def wanted(labels: list[str]) -> list[str]:
        names[:] = [base.pick({"bop": "Bay of Plenty"}.get(base.plain(args.region), args.region), labels, "Work and Income region")] if args.region else labels
        return names

    rows, periods = series(source, args, "region", "region", wanted)
    crosses = mw.period_key(periods[0]) < mw.period_key("Mar_24") and {"Central", "Wellington"} & set(names)
    return source.answer(rows, [KAPITI] if crosses else [], benefits=ALL,
                         other_region="'Other' is national units such as contact and processing centres, wherever the person lives")


def shares(found: mw.Table, rows: list[mw.Row], name: str | None, source: Quarterly, field: str, flow: str) -> list[dict[str, Any]]:
    """Rows of a latest-quarter table: the count and MSD's own percentage for one benefit, or all main benefits."""
    column = name or "Total"
    out = []
    for row in rows:
        where = f"{row.label}, {column}, {files.words(found.period)}"
        try:
            count, share = row.cells[(column, "Number")], row.cells[(column, "%")]
        except KeyError:
            raise SkillError(6, "The columns of the latest-quarter table have changed") from None
        out.append({field: row.label, "benefit": ALL if column == "Total" else column, "quarter": files.words(found.period),
                    "quarter_end": files.end(found.period), **files.number(count, flow, where, source.notes),
                    **files.number(share, "published_percent", where, source.notes)})
    return out


def reasons(args: Any) -> Answer:
    source = Quarterly()
    if args.benefit and base.plain(args.benefit) not in ("all", "total", "all main benefits"):
        found = source.table("cancels", "benefit-reason")
        if args.trend or args.quarter and mw.parse_period(args.quarter) != found.period:
            raise SkillError(7, f"MSD publishes reasons for one benefit only for the newest quarter ({files.words(found.period)}). "
                                "Leave out --benefit for five years of reasons across all main benefits")
        name = benefit(args.benefit, [c[0] for c in found.columns if c[-1] == "Number"])
        labels = [r.label for r in found.rows]
        chosen = [base.pick(args.reason, labels, "cancellation reason")] if args.reason else labels
        return source.answer(shares(found, [found.find(x) for x in chosen], name, source, "reason", "cancels"))
    found = source.table("cancels", "reason")
    labels = [r.label for r in found.rows]
    chosen = [base.pick(args.reason, labels, "cancellation reason")] if args.reason else labels
    rows = [{"reason": label, "benefit": ALL, "quarter": files.words(period), "quarter_end": files.end(period),
             **files.number(found.find(label).cells[period], "cancels", f"{label}, {files.words(period)}", source.notes)}
            for period in files.choose(args.quarter, args.trend, found.columns, "quarter") for label in chosen]
    return source.answer(rows)


def people(args: Any) -> Answer:
    source = Quarterly()
    rows, flows = [], FLOWS[args.flow]
    for flow in flows:
        found = source.table(flow, "people")
        name = benefit(args.benefit, [c[0] for c in found.columns if c[-1] == "Number"]) if args.benefit else "Total"
        picked = [r for r in found.rows if r.group == GROUPS[args.by] and not mw.is_total(r.label) and "not specified" not in r.label]
        if not picked:
            raise SkillError(6, f"The latest-quarter {flow} table no longer has a {GROUPS[args.by]!r} block")
        if args.by == "ethnicity":
            picked += [r for r in found.rows if "recorded ethnicity" in r.label or "not specified" in r.label]
        rows += [{"flow": flow, **{k: v for k, v in row.items() if k != flow}, "events": row[flow],
                  **({"events_withheld": row[f"{flow}_withheld"]} if f"{flow}_withheld" in row else {})}
                 for row in (dict(r) for r in shares(found, picked, name, source, args.by, flow))]
        for row in rows:
            row.pop(f"{row['flow']}_withheld", None)
    return source.answer(rows, [ETHNICITY] if args.by == "ethnicity" else [])


def monthly(args: Any) -> Answer:
    release = files.newest(files.MONTHLY, "monthly-benefits-update")
    sheets = [name for name in release.book.paths if re.search(r"^\d+ grants (?:and )?cancels$", mw.fold(name))]
    if len(sheets) != 1:
        raise SkillError(6, "The monthly workbook no longer has one 'Grants & cancels' sheet")
    tables = release.tables(sheets[0])
    pairs: dict[str, tuple[mw.Table, mw.Table]] = {}
    for flows, why in zip(tables, tables[1:]):
        if [r.label for r in flows.rows] == ["Grants", "Cancels"] and "by selected reason" in mw.fold(why.corner) and flows.headings:
            pairs[flows.headings[-1].replace(" (total)", "").replace("–", "-")] = (flows, why)
    if ALL not in pairs or 2 * len(pairs) != len(tables):
        raise SkillError(6, "The monthly grants and cancellations tables have changed")
    name = ALL if not args.benefit or base.plain(args.benefit) in ("all", "total") else base.pick(
        {"js": "Jobseeker Support", "jobseeker": "Jobseeker Support", "sps": "Sole Parent Support"}.get(base.plain(args.benefit), args.benefit), list(pairs), "benefit")
    flows, why = pairs[name]
    if release.period not in flows.columns or flows.columns != why.columns:
        raise SkillError(6, "The monthly tables must cover the same months including the release month")
    notes: list[str] = []
    rows = []
    for period in files.choose(args.month, args.trend, flows.columns, "month"):
        where = f"{name}, {files.words(period)}"
        row: dict[str, Any] = {"benefit": name, "month": files.words(period), "month_end": files.end(period),
                               **files.number(flows.find("Grants").cells[period], "grants", f"{where}, grants", notes),
                               **files.number(flows.find("Cancels").cells[period], "cancels", f"{where}, cancels", notes)}
        reasons = {r.label: files.number(r.cells[period], "n", f"{where}, {r.label}", notes) for r in why.rows}
        row["cancels_by_reason"] = {label: item["n"] for label, item in reasons.items()}
        withheld = {label: item["n_withheld"] for label, item in reasons.items() if "n_withheld" in item}
        if withheld:
            row["cancels_by_reason_withheld"] = withheld
        rows.append(row)
    return answer(release, rows, notes, len(notes), files.MONTHLY, 4, benefits_available=list(pairs),
                  reasons="The monthly reasons are only three groups. The quarterly reasons are more detailed, so 'Other' is not the same in both")


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="MSD main benefit grants and cancellations")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("monthly", monthly, "newest months: grants, cancellations and three reasons"),
                            ("quarterly", quarterly, "grants and cancellations by benefit, by quarter"),
                            ("reasons", reasons, "why benefits were cancelled, by quarter"),
                            ("regions", regions, "grants and cancellations by Work and Income region, by quarter"),
                            ("people", people, "newest quarter by gender, age or ethnicity")):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name != "regions":
            command.add_argument("--benefit", help="one benefit, such as Jobseeker or 'Sole Parent'. Default: see the command")
        if name in ("quarterly", "regions", "people"):
            command.add_argument("--flow", choices=list(FLOWS), default="both", help="grants, cancels or both (default)")
        if name == "monthly":
            command.add_argument("--month", help="month such as Nov-26 or 2026-11. Default: the newest")
        elif name != "people":
            command.add_argument("--quarter", help="quarter such as Sep-26 or 2026-09. Default: the newest")
        if name != "people":
            command.add_argument("--trend", action="store_true", help="every published period")
        if name == "reasons":
            command.add_argument("--reason", help="one reason, such as 'obtained work' or study")
        if name == "regions":
            command.add_argument("--region", help="one Work and Income region")
        if name == "people":
            command.add_argument("--by", choices=list(GROUPS), required=True, help="breakdown")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=files.QUARTERLY, publisher=files.PUBLISHER, licence=files.LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
