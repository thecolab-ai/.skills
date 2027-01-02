#!/usr/bin/env python3
"""Students getting a Student Allowance or a Student Loan, and the dollars, from MSD's StudyLink statistics."""
from __future__ import annotations

import re
from typing import Any

import msd_files as files
import msd_workbook as mw
import pdf_text
import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-studylink-uptake"
INDEX = files.ROOT + "studylink/index.html"
ARCHIVE = files.ROOT + "studylink/archive/index.html"
NOTICE = ("Each figure covers January to the end of the month named, in that year. It is a running total: do not add or subtract releases. "
          "Compare only the same months. Counts are students, rounded by MSD to base 3. Dollars are NZD, not adjusted for inflation.")
SCHEMES = {"allowance": "Student Allowance", "loan": "Student Loan"}
MAIN = r"^1 numbers and amounts$"
SHEETS = {
    "provider": r"^\d provider type$", "provider-dollars": r"^\d (?:allowance|fees) by provider$", "age": r"^\d gender by age$", "gender": r"^\d gender by age$",
    "residence": r"^\d residential status$", "ethnicity": r"^\d ethnicity$", "circumstances": r"^\d personal\b", "relationship": r"^\d relationship status$",
}
ALLOWANCE_ONLY = ("circumstances", "relationship")
ETHNICITY = "Ethnicity is total response: a student counts in every group they identify with, so groups add to more than the total"
PROVIDER = ("Provider types, not named institutions. A joined name such as 'PTE/University' is students at both types. "
            "Te Pūkenga (NZIST) and polytechnics are one type. From 1 January 2026 NZIST began to be broken up")


def releases(archive: bool) -> dict[str, dict[str, str]]:
    """Links to each release's files, by the period in the link's words. The index has the newest, the archive the rest."""
    found: dict[str, dict[str, str]] = {}
    for url in (INDEX, ARCHIVE) if archive else (INDEX,):
        linked = False
        for node in base.fetch_page(url, files.HOSTS).find("a[href]"):
            target, label = base.absolute(url, node.get("href")), base.words(node)
            named = re.search(r"January to ([A-Z][a-z]+) (20\d\d)", label)
            if not named or not (period := mw.parse_period(f"{named[1]} {named[2]}")):
                continue
            kind = "dashboard" if label.startswith("Student Support Update") and target.lower().endswith(".pdf") else next(
                (k for k, name in SCHEMES.items() if name in label and "data" in label.lower() and target.lower().endswith(".xlsx")), None)
            if kind:
                linked = True
                found.setdefault(period, {}).setdefault(kind, target)
        if not linked:
            raise SkillError(6, f"No StudyLink statistics files are linked on {url}")
    return found


def pick(asked: str | None, kind: str) -> tuple[str, str]:
    """(period, link) of the newest release, or of the one asked for."""
    period = None
    if asked is not None and not (period := mw.parse_period(asked)):
        raise SkillError(2, f"Not a month: {asked!r}. Write the last month of the release, such as Jun-26")
    found = {p: links[kind] for p, links in releases(False).items() if kind in links}
    if period and period not in found:
        found |= {p: links[kind] for p, links in releases(True).items() if kind in links}
        if found and period not in found:
            known = sorted(found, key=mw.period_key)
            raise SkillError(2, f"No release to {asked!r}. There is one for each quarter, from {files.words(known[0])} to {files.words(known[-1])}")
    if not found:
        raise SkillError(6, f"No {kind} file is linked on {INDEX}")
    period = period or max(found, key=mw.period_key)
    return period, found[period]


def span(period: str, year: int | None = None) -> str:
    month, newest = files.words(period).split()
    return f"January to {month} {year or newest}"


def label(text: str) -> str:
    """A row's name without MSD's footnote number ('COE/NZIST/Polytechnic1')."""
    return re.sub(r"(?<=[a-zāēīōū])\d$", "", base.clean(text))


class Book:
    """One scheme's workbook."""

    def __init__(self, scheme: str, asked: str | None):
        self.scheme, self.notes = scheme, []
        self.period, self.url = pick(asked, scheme)
        self.book = files.Release(self.period, self.url, base.fetch(self.url, files.HOSTS)).book

    def rows(self, title: str) -> tuple[dict[int, int], list[list[str]]]:
        """One sheet as ({year: column}, rows under the headings)."""
        names = [s for s in self.book.paths if re.search(title, mw.fold(s))]
        if len(names) != 1:
            raise SkillError(6, f"The sheets of the {SCHEMES[self.scheme]} workbook have changed: {self.url}")
        rows = [[base.clean(c) for c in row] for row in self.book.rows(names[0])]
        head = next((i for i, row in enumerate(rows) if sum(bool(re.fullmatch(r"(?:19|20)\d\d", c)) for c in row) > 2), None)
        covers = " ".join(c for row in rows[:head] for c in row)
        if head is None or span(self.period) not in covers:
            raise SkillError(6, f"The sheet {names[0].strip()!r} no longer covers {span(self.period)}: {self.url}")
        years = {int(c): i for i, c in enumerate(rows[head]) if re.fullmatch(r"(?:19|20)\d\d", c)}
        if max(years) != mw.period_key(self.period)[0]:
            raise SkillError(6, f"The newest year on the sheet {names[0].strip()!r} is {max(years)}: {self.url}")
        width = max(years.values()) + 2
        return years, [row + [""] * (width - len(row)) for row in rows[head + 1:]]

    def years(self, args: Any, years: dict[int, int]) -> list[int]:
        """The newest year and the one before, one year, or every year."""
        if args.trend and args.year is not None:
            raise SkillError(2, "Use --trend or --year, not both")
        if args.trend:
            return sorted(years)
        if args.year is None:
            return sorted(years)[-2:]
        if args.year not in years:
            raise SkillError(2, f"No year {args.year}. This release has {min(years)} to {max(years)}")
        return [args.year]

    def answer(self, rows: list[dict[str, Any]], warnings: list[str] | None = None, **extra: Any) -> Answer:
        old = files.stale(self.period, 7) if self.newest else []
        return Answer(rows, source_url=self.url, latest_data=span(self.period), warnings=old + (warnings or []) + self.notes, skipped=len(self.notes),
                      notice=NOTICE, **extra)

    newest = True


def component(text: str) -> str:
    """One name for a component, which MSD heads 'Fees', 'Total fees' and 'Average fees'."""
    name = mw.fold(text)
    if name in ("total", "total number", "total number of students", "total amount paid"):
        return "total"
    return re.sub(r"^(?:total|average) ", "", name).replace("repayments and", "repayment and")


def totals(args: Any) -> Answer:
    book = Book(args.command, args.release)
    book.newest = args.release is None
    years, rows = book.rows(MAIN)
    chosen = book.years(args, years)
    parts = {"counts": "students", "amounts": "amount_nzd", "averages": "average_nzd"}
    found: dict[str, dict[str, Any]] = {}
    field = None
    first = min(years.values())
    for row in rows:
        name = " ".join(filter(None, row[:first]))
        if mw.fold(name) in parts:
            field = parts[mw.fold(name)]
        elif name and field and any(row[i] for i in years.values()):
            entry = found.setdefault(component(name), {"name": label(name) if field == "students" else name, "cells": {}})
            entry["cells"][field] = row
    if set(parts.values()) - {f for e in found.values() for f in e["cells"]} or "total" not in found:
        raise SkillError(6, f"The counts, amounts and averages have changed: {book.url}")
    out = []
    for year in chosen:
        for key, entry in found.items():
            name = "Total" if key == "total" else entry["name"]
            item: dict[str, Any] = {"component": name, "year": year, "covers": span(book.period, year)}
            for part, row in entry["cells"].items():
                item |= files.number(row[years[year]], part, f"{name}, {year}, {part}", book.notes)
            out.append(item)
    extra = {"total": "Total counts each student once. A student can have several components, so components add to more",
             "allowance": {"accommodation": "Accommodation is paid on top of a Student Allowance"},
             "loan": {"refunds": "Repayments and refunds are money going back, so the amount is negative. No dollar total is published in this file"}}
    return book.answer(out, scheme=SCHEMES[args.command], reading=[extra["total"], *extra[args.command].values()])


def breakdown(args: Any) -> Answer:
    if args.by in ALLOWANCE_ONLY and args.scheme != "allowance":
        raise SkillError(7, f"MSD publishes {args.by} only for the Student Allowance")
    book = Book(args.scheme, args.release)
    book.newest = args.release is None
    years, rows = book.rows(SHEETS[args.by])
    chosen, first = book.years(args, years), min(years.values())
    dollars, field = args.by == "provider-dollars", args.by.replace("-dollars", "")
    wanted, age, zeroes = [], "", 0
    for row in rows:
        names = [label(c) for c in row[:first] if c]
        if not names or not any(row[i] for i in years.values()):
            continue  # a blank row or a footnote
        name = names[-1]
        if args.by in ("age", "gender"):
            age = names[0] if len(names) > 1 else age
            if (name != "Total") if args.by == "age" else (age != "Total"):
                continue
            name = age if args.by == "age" else name
        wanted.append((name, row))
    if len(wanted) < 3 or not any(mw.is_total(name) for name, _ in wanted):
        raise SkillError(6, f"The {args.by} table has changed: {book.url}")
    out = []
    for name, row in wanted:
        if all(re.fullmatch(r"0(?:\.0+)?", row[years[y]]) for y in chosen):
            zeroes += 1
            continue
        for year in chosen:
            column = years[year]
            where = f"{name}, {year}"
            item = {field: name, "year": year, "covers": span(book.period, year), **files.number(row[column], "amount_nzd" if dollars else "students", where, book.notes)}
            if not dollars and row[column + 1] and column + 1 not in years.values():
                share = files.number(row[column + 1], "published_percent", where, book.notes)
                if share["published_percent"] is not None:
                    share["published_percent"] = round(share["published_percent"] * 100)
                item |= share
            out.append(item)
    out.sort(key=lambda r: r["year"])
    warnings = [ETHNICITY] if args.by == "ethnicity" else [PROVIDER] if field == "provider" else []
    return book.answer(out, warnings, scheme=SCHEMES[args.scheme], zero_rows_left_out=zeroes,
                       **({"dollars": "Allowance paid" if args.scheme == "allowance" else "Fees borrowed"} if dollars else {}))


def overview(args: Any) -> Answer:
    """Students in either scheme and in both, from the first page of the dashboard. Each figure must agree with the others."""
    period, url = pick(args.release, "dashboard")
    try:
        document = pdf_text.read_pdf(base.fetch(url, files.HOSTS))
    except pdf_text.PdfError as exc:
        raise SkillError(6, f"The student support dashboard could not be read ({exc}): {url}") from exc
    rows = document[0]["rows"]
    text = base.clean(" ".join(row["text"] for row in rows)).replace(" | ", " ")
    whole = r"(\d{1,3}(?:,\d{3})+)"

    def figures(pattern: str) -> set[int]:
        return {int(n.replace(",", "")) for n in re.findall(pattern, text)}

    printed = figures(whole)

    def near(number: int) -> int | None:
        """The printed figure this close to *number*. MSD rounds each to base 3 on its own, so sums can differ slightly."""
        hits = [n for n in printed if abs(n - number) <= 6]
        return hits[0] if len(hits) == 1 else None

    fits = []
    for either in figures(whole + r" students received student support"):
        for allowance in (labelled := figures(whole + r" students\b")):
            for loan in labelled:
                rest = [near(allowance + loan - either), near(either - allowance), near(either - loan)]
                if allowance < loan < either and all(rest):
                    fits.append((either, loan, allowance, *rest))
    if span(period) not in text or len(fits) != 1:
        raise SkillError(6, f"The dashboard's figures could not be matched to its labels. Read it at {url}")
    names = zip(("Either scheme", "Student Loan scheme", "Student Allowance scheme", "Both schemes", "Student Loan only", "Student Allowance only"), fits[0])
    change = re.search(whole + r" (more|fewer) students \((?:up|down) (\d+(?:\.\d+)?)", text)
    note = {"change_on_same_months_a_year_before": f"{change[1]} {change[2]} students in either scheme ({change[3]} percent)"} if change else {}
    return Answer([{"group": name, "students": n, "covers": span(period)} for name, n in names], source_url=url, latest_data=span(period),
                  warnings=files.stale(period, 7) if args.release is None else [], notice=NOTICE, **note)


def listing(args: Any) -> Answer:
    found = releases(True)
    order = sorted(found, key=mw.period_key, reverse=True)
    return Answer([{"release": files.words(p), "covers": span(p), "allowance": found[p].get("allowance"), "loan": found[p].get("loan"),
                    "dashboard": found[p].get("dashboard")} for p in order], source_url=ARCHIVE, latest_data=span(order[0]))


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="StudyLink statistics: Student Allowance and Student Loan uptake")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("overview", overview, "students in either scheme, in each and in both"),
                            ("allowance", totals, "Student Allowance: students, dollars and averages"),
                            ("loan", totals, "Student Loan: students, dollars and averages by component"),
                            ("breakdown", breakdown, "one scheme by provider type, age, gender, ethnicity and so on"),
                            ("releases", listing, "every release and its files")):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name != "releases":
            command.add_argument("--release", help="an earlier release by its last month, such as Dec-25 for the whole of 2025")
        if name in ("allowance", "loan", "breakdown"):
            command.add_argument("--year", type=int, help="one year. Default: the newest and the one before")
            command.add_argument("--trend", action="store_true", help="every year, same months")
        if name == "breakdown":
            command.add_argument("--scheme", choices=list(SCHEMES), required=True)
            command.add_argument("--by", choices=list(SHEETS), required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=INDEX, publisher=files.PUBLISHER, licence=files.LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
