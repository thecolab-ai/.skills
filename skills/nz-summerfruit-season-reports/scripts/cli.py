#!/usr/bin/env python3
"""Summerfruit NZ season reports: dated bulletins on fruit development and growing conditions."""
from __future__ import annotations

import re
import statistics
from datetime import date
from typing import Any, Callable

import pdf_text
import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-summerfruit-season-reports"
START = "https://www.summerfruitnz.co.nz/industry"
HOSTS = ("www.summerfruitnz.co.nz",)
PUBLISHER = "Summerfruit New Zealand"
LICENCE = "© Summerfruit NZ, all rights reserved, no open licence identified"
NOTICE = "Summerfruit NZ's own observations on the report date, quoted. Not a forecast, live weather or advice."
STALE_DAYS = 60
MOST_REPORTS = 6
REGIONS = {
    "central-otago": ("Central Otago", r"\botago\b|cromwell|ettrick|rockview|roxburgh|earnscleugh|\bclyde\b"),
    "hawkes-bay": ("Hawke's Bay", r"\bhawkes? bay\b|twyford|bayview|lawn road|hastings|napier"),
}
LIGATURES = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"})


# -- finding the reports ---------------------------------------------------------------------


def season_page() -> tuple[str, str]:
    """The newest 'Season Reports' page in the site menu, as (season, address). Its address changes each year."""
    found: dict[str, str] = {}
    for node in base.fetch_page(START, HOSTS).find("a[href]"):
        named = re.fullmatch(r"(20\d\d) (\d\d) season reports?", base.plain(base.words(node)))
        if named:
            found[f"{named[1]}-{named[2]}"] = base.absolute(START, node.get("href"))
    if not found:
        raise SkillError(6, "The site menu no longer links a 'Season Reports' page")
    season = max(found)
    return season, found[season]


def listing() -> tuple[str, str, list[dict[str, Any]], list[str]]:
    season, url = season_page()
    page = base.fetch_page(url, HOSTS)
    rows, warnings = [], []
    for node in page.find("a[href]"):
        target = base.absolute(url, node.get("href"))
        if not re.search(r"\.pdf$", target.split("?")[0], re.I) or "season reports" in base.plain(base.words(node)):
            continue
        label = base.words(node)
        try:
            rows.append({"date": report_date(label, target, season).isoformat(), "title": label, "season": season, "url": target})
        except ValueError:
            warnings.append(f"Skipped a report with no readable date: {label[:60]!r} {target}")
    if not rows and not warnings and "season reports" not in base.plain(base.words(page.root)):
        raise SkillError(6, "The season reports page has changed")
    rows.sort(key=lambda r: r["date"], reverse=True)
    return season, url, rows, warnings


def report_date(label: str, url: str, season: str) -> date:
    """The listed day and month, in the year given by the file name or else by the season (July to June)."""
    named = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\b", label)
    filed = re.search(r"/(20\d\d)-(\d\d)-(\d\d)-", url)
    month = base.month_number(named[2]) if named else None
    if named and month:
        year = int(filed[1]) if filed else int(season[:4]) + (month < 7)
        return date(year, month, int(named[1]))
    if filed:
        return date(int(filed[1]), int(filed[2]), int(filed[3]))
    raise ValueError(label)


def chosen(rows: list[dict[str, Any]], wanted: str) -> list[dict[str, Any]]:
    if wanted == "all":
        return rows
    if wanted == "latest":
        return rows[:1]
    found = [r for r in rows if r["date"] == wanted]
    if not found:
        raise SkillError(2, f"No report dated {wanted!r}. Listed: {', '.join(r['date'] for r in rows)}")
    return found


# -- reading a report ------------------------------------------------------------------------


def read(report: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """The report's visible text lines with page and position, and what could not be read."""
    body = base.fetch(report["url"], HOSTS)
    try:
        pages = pdf_text.read_pdf(body)
    except pdf_text.PdfError as exc:
        raise SkillError(6, f"The report of {report['date']} could not be read ({exc}): {report['url']}") from exc
    lines, warnings, unread = [], [], 0
    for page in pages:
        if page["unreadable"] and not page["rows"]:
            unread += 1
            warnings.append(f"{report['date']}: page {page['page']} could not be read ({page['unreadable']})")
        for row in page["rows"]:
            if not row["hidden"] and not row["way"]:
                lines.append({"page": page["page"], "y": row["y"], "text": base.clean(row["text"].translate(LIGATURES)),
                              "cells": [base.clean(c[0].translate(LIGATURES)) for c in row["cells"]]})
    if not lines:
        raise SkillError(6, f"The report of {report['date']} has no readable text: {report['url']}")
    heading = " ".join(line["text"] for line in lines[:3])
    stated = re.search(r"\b([A-Z][a-z]+)\s+(20\d\d)\b", heading)
    if stated and base.month_number(stated[1]) and (int(stated[2]), base.month_number(stated[1])) != tuple(map(int, report["date"].split("-")[:2])):
        warnings.append(f"The report's own heading says {stated[0]}, but it is listed and filed as {report['date']}. The listed date is used")
    return lines, warnings


def passages(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Paragraphs with their section. Tables, chart captions and the byline are left out."""
    gaps = [a["y"] - b["y"] for a, b in zip(lines, lines[1:]) if a["page"] == b["page"] and a["y"] > b["y"]]
    usual = statistics.median(gaps) if gaps else 0
    groups: list[list[dict[str, Any]]] = []
    for line in lines:
        last = groups[-1][-1] if groups else None
        if last is None:
            new = True
        elif last["page"] == line["page"]:
            new = last["y"] - line["y"] > 1.25 * usual or len(last["cells"]) > 1 or len(line["cells"]) > 1
        else:
            new = bool(re.search(r"[.!?:]$", last["text"])) or len(line["cells"]) > 1
        if new:
            groups.append([])
        groups[-1].append(line)
    out, section, caption = [], None, False
    for group in groups:
        text = " ".join(line["text"] for line in group)
        if re.match(r"figure \d+", text, re.I):
            caption = not text.endswith(".") and len(group) > 1
            continue
        if len(group[0]["cells"]) > 1 or re.fullmatch(r"ends\.?", text, re.I):
            continue
        if len(group) <= 2 and len(text) < 90 and not re.search(r"[.!?)]$", text):
            section = None if re.search(r"\bmanager\b|\|", text, re.I) else text
            continue
        if len(text) < 40 or caption and len(group) == 1:
            caption = False
            continue
        key = base.plain(text)
        out.append({"page": group[0]["page"], "section": section,
                    "regions": [name for name, words in REGIONS.values() if re.search(words, key)], "text": text})
    return out


def station_rows(lines: list[dict[str, Any]], report: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    head = next((i for i, l in enumerate(lines) if len(l["cells"]) > 2 and base.plain(l["cells"][0]) == "station"), None)
    if head is None:
        return [], []
    names = [base.plain(c) for c in lines[head]["cells"]]
    units = lines[head + 1]["cells"] if head + 1 < len(lines) else []
    title = next((l["text"] for l in reversed(lines[:head]) if "since" in l["text"].lower() and "rainfall" in l["text"].lower()), "")
    since = base.long_date(title)
    if names[1:3] != ["rainfall", "et"] or [base.plain(u) for u in units[:2]] != ["mm", "mm"] or not since:
        raise SkillError(6, f"The station table in the report of {report['date']} has changed: {report['url']}")
    rows, warnings, region = [], [], None
    for line in lines[head + 2:]:
        cells = line["cells"]
        if len(cells) == 1:
            area = next((name for name, words in REGIONS.values() if re.search(words, base.plain(cells[0])) and len(cells[0]) < 30), None)
            region = area or region
            if re.fullmatch(r"ends\.?", cells[0], re.I) or len(cells[0]) > 60:
                break
            continue
        # The PDF sets some figures loosely, so "158 .6" is one number. A row must still have every column.
        numbers = [re.sub(r"\s", "", c) for c in cells[1:]]
        if len(cells) != len(names) or not all(re.fullmatch(r"\d+(?:\.\d+)?", n) for n in numbers):
            warnings.append(f"Skipped a station row that could not be read: {line['text'][:80]!r}")
            continue
        rows.append({"station": cells[0], "region": region, "rainfall_mm": float(numbers[0]), "evapotranspiration_mm": float(numbers[1]),
                     "since": since.isoformat(), "report_date": report["date"], "url": report["url"]})
    if not rows:
        raise SkillError(6, f"The station table in the report of {report['date']} has no readable rows: {report['url']}")
    return rows, warnings


# -- commands --------------------------------------------------------------------------------


def open_reports(wanted: str) -> tuple[str, list[dict[str, Any]], list[str], int, str]:
    if wanted not in ("latest", "all") and not re.fullmatch(r"20\d\d-\d\d-\d\d", wanted):
        raise SkillError(2, f"--report {wanted!r} is not latest, all or a date such as 2026-11-11")
    season, url, rows, warnings = listing()
    if not rows:
        if warnings:
            raise SkillError(6, "No report on the season page has a readable date: " + "; ".join(warnings))
        return url, [], [], 0, season
    picked = chosen(rows, wanted)
    undated = len(warnings)
    left = len(picked[MOST_REPORTS:])
    if left:
        warnings.append(f"Only the newest {MOST_REPORTS} reports were read. {left} older ones were not")
    if wanted == "latest":
        age = (base.today() - date.fromisoformat(picked[0]["date"])).days
        if age > STALE_DAYS:
            warnings.append(f"The latest report is {age} days old. Reports come out only during the season")
    return url, picked[:MOST_REPORTS], warnings, left + (undated if wanted in ("latest", "all") else 0), season


def read_each(picked: list[dict[str, Any]], use: Callable[[dict[str, Any]], tuple[Any, list[str]]]) -> tuple[list[Any], list[str], int, list[dict[str, Any]], SkillError | None]:
    """Use each report. One that cannot be read is left out and counted, unless none can be."""
    failure = None
    found, warnings, skipped, done = [], [], 0, []
    for report in picked:
        try:
            result, notes = use(report)
        except SkillError as exc:
            if exc.code == 4 or len(picked) == 1:
                raise
            failure = exc
            warnings.append(f"The report of {report['date']} was left out: {exc}")
            skipped += 1
            continue
        found.append((report, result))
        warnings += notes
        skipped += sum("could not be read" in n for n in notes)
        done.append(report)
    return found, warnings, skipped, done, failure


def singular(text: str) -> str:
    """For comparing topics, so that 'cherry' also finds 'cherries' and 'peaches' finds 'peach'."""
    text = re.sub(r"(?<=\w\w)ies\b", "y", base.plain(text))
    return re.sub(r"(?<=ch|sh)es\b|(?<=\w\w[^\Wsui])s\b", "", text)


def answer(url: str, results: list[dict[str, Any]], picked: list[dict[str, Any]], season: str, warnings: list[str], **more: Any) -> Answer:
    source = picked[0]["url"] if len(picked) == 1 else url
    return Answer(results, source_url=source, latest_data=max((r["date"] for r in picked), default=None), warnings=warnings,
                  season=season, listing_url=url, notice=NOTICE, reports_read=[r["date"] for r in picked], **more)


def reports(_args: Any) -> Answer:
    season, url, rows, warnings = listing()
    return Answer(rows, source_url=url, latest_data=rows[0]["date"] if rows else None, warnings=warnings, skipped=len(warnings),
                  season=season, empty=f"The {season} page lists no reports yet.")


def observations(args: Any) -> Answer:
    url, picked, warnings, skipped, season = open_reports(args.report)
    found, left_out = [], 0
    pages, notes, missed, picked, failure = read_each(picked, read)
    for report, lines in pages:
        for item in passages(lines):
            fits = (REGIONS[args.region][0] in item["regions"] if args.region else bool(item["regions"]) or bool(args.topic)) and (
                not args.topic or singular(args.topic) in singular(item["text"]))
            left_out += not fits
            if fits:
                found.append({"report_date": report["date"], **item, "url": report["url"]})
    where = f" for {REGIONS[args.region][0]}" if args.region else ""
    about = f" mentions {args.topic!r}" if args.topic else " was found"
    if failure and not found:
        raise failure
    return answer(url, found, picked, season, warnings + notes, skipped=skipped + missed, other_passages_not_shown=left_out,
                  empty=f"No passage{where}{about} in the reports read." if picked else f"The {season} page lists no reports yet.")


def stations(args: Any) -> Answer:
    url, picked, warnings, skipped, season = open_reports(args.report)

    def table(report: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
        lines, notes = read(report)
        rows, odd = station_rows(lines, report)
        return rows, notes + odd

    tables, notes, missed, picked, failure = read_each(picked, table)
    found = [r for _, rows in tables for r in rows if not args.region or r["region"] == REGIONS[args.region][0]]
    if failure and not found:
        raise failure
    return answer(url, found, picked, season, warnings + notes, skipped=skipped + missed,
                  other_columns="The report also prints its own water deficit estimates. See the PDF",
                  empty="The reports read have no station table." if picked else f"The {season} page lists no reports yet.")


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="Summerfruit NZ season reports")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("reports", reports, "the season's reports with dates and links"),
                            ("observations", observations, "quoted passages by region or topic"),
                            ("stations", stations, "rainfall and evapotranspiration by weather station")):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name != "reports":
            command.add_argument("--report", default="latest", help="latest (default), all, or a listed date such as 2026-11-11")
            command.add_argument("--region", choices=sorted(REGIONS), help="one growing region")
        if name == "observations":
            command.add_argument("--topic", help="a word or phrase, such as cherry, apricots, rain or GDD")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=START, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
