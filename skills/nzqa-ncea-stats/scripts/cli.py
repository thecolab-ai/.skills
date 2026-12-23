#!/usr/bin/env python3
"""NCEA, University Entrance and Scholarship results from NZQA's yearly statistics files."""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import pathlib
import re
import sys
import unicodedata
import urllib.parse
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SITE = "https://www2.nzqa.govt.nz"
INDEX = SITE + "/ncea/understanding-secondary-quals/secondary-school-stats/"
HOSTS = ("www2.nzqa.govt.nz",)
PUBLISHER = "New Zealand Qualifications Authority (NZQA)"
LICENCE = "CC BY 4.0 (https://www2.nzqa.govt.nz/about-this-site/copyright/); attribute NZQA"

# option -> (part of the file name, column in that file)
GROUPS = {
    "region": ("Region-", "Region"),
    "gender": ("Gender-", "Gender"),
    "ethnicity": ("Ethnicity-", "Ethnicity"),
    "equity": ("School-Equity-Index-Group-", "School Equity Index Group"),
}
QUALIFICATIONS = {"1": "NCEA Level 1", "2": "NCEA Level 2", "3": "NCEA Level 3", "ue": "University Entrance"}
REQUIREMENTS = {"literacy": "Level 1 Literacy", "numeracy": "Level 1 Numeracy",
                "literacy-numeracy": "Level 1 Literacy and Numeracy"}
SCHOOL_NOTE = "National and regional totals only. NZQA publishes no results for individual schools in these files"
WITHHELD_NOTE = "Blank figures: NZQA withholds results for groups of fewer than 5 students, and some rows had no results. They are not zero"
SMALL_NOTE = "small_cohort marks groups of fewer than 30 students, whose rates swing widely from year to year"
ETHNICITY_NOTE = "Students can be counted in more than one ethnic group, so do not add the groups together"
EQUITY_NOTE = "'More' means schools whose students face more socioeconomic barriers. It does not measure school quality. Private schools and Te Kura are left out"


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def fold(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).casefold()
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def fetch(url: str, accept: str) -> bytes:
    try:
        return nzfetch.fetch_bytes(url, accept=accept, timeout=45, expect_json=False, allowed_hosts=HOSTS)[0]
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: blocked: {exc}") from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"NZQA unavailable: {exc}") from exc


def year_pages() -> dict[int, str]:
    page = fetch(INDEX, "text/html").decode("utf-8", "replace")
    pages = {int(year): SITE + path for path, year in re.findall(r'href="(/ncea/understanding-secondary-quals/secondary-school-stats/(?:data-)?(20\d\d)/)"', page)}
    if not pages:
        raise SkillError(6, "NZQA's statistics page no longer lists its years")
    return pages


def csv_links(year: int | None = None) -> tuple[int, str, list[str]]:
    pages = year_pages()
    chosen = max(pages) if year is None else year
    if chosen not in pages:
        raise SkillError(2, f"NZQA lists no statistics page for {chosen}; it has {', '.join(map(str, sorted(pages)))}")
    page = fetch(pages[chosen], "text/html").decode("utf-8", "replace")
    links = sorted({urllib.parse.urljoin(SITE, html.unescape(link)) for link in re.findall(r'href="([^"]+\.csv)"', page, re.I)})
    if not links:
        raise SkillError(6, f"NZQA's {chosen} statistics page lists no CSV files")
    return chosen, pages[chosen], links


def decode(body: bytes) -> str:
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("cp1252")  # some files are saved in the older Windows encoding


def load(stem: str, group: str | None, columns: tuple[str, ...]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Find the newest file of one kind and read it."""
    year, page, links = csv_links()
    part, group_column = GROUPS[group] if group else ("", None)
    pattern = re.compile(rf"/{re.escape(stem)}-National-{re.escape(part)}{year}-(\d{{8}})\.csv$", re.I)
    found = [(match.group(1), link) for link in links if (match := pattern.search(link))]
    if len(found) != 1:
        raise SkillError(6, f"expected one {stem} file{f' by {group}' if group else ''} for {year}, found {len(found)}")
    published, url = found[0]
    reader = csv.DictReader(io.StringIO(decode(fetch(url, "text/csv,*/*"))), strict=True)
    needed = {*columns, "Academic Year", "Cohort Warning"} | ({group_column} if group_column else set())
    try:
        missing = needed - set(reader.fieldnames or [])
        if missing:
            raise SkillError(6, f"NZQA changed the {stem} file; missing columns: {', '.join(sorted(missing))}")
        rows = list(reader)
    except csv.Error as exc:
        raise SkillError(6, f"NZQA's {stem} file is damaged: {exc}") from exc
    if not rows or any(None in row or None in row.values() for row in rows):
        raise SkillError(6, f"NZQA's {stem} file is empty or cut short")
    newest = max(int(row["Academic Year"]) for row in rows)
    if newest != year:
        raise SkillError(6, f"NZQA's {year} file stops at {newest}")
    return rows, {"url": url, "page": page, "year": year, "published": f"{published[:4]}-{published[4:6]}-{published[6:]}"}


def percent(value: str) -> float | None:
    if not value:
        return None
    share = float(value)
    if not 0 <= share <= 1:  # also refuses NaN
        raise ValueError(f"a rate of {value}, which should be from 0 to 1")
    return round(share * 100, 1)


def whole(value: str) -> int | None:
    return int(value) if value else None


def pick(rows: list[dict[str, str]], column: str, wanted: str, label: str) -> set[str]:
    names = sorted({row[column] for row in rows})
    if fold(wanted) == "all":
        return set(names)
    found = {name for name in names if fold(name) == fold(wanted)}
    if not found:
        part = {name for name in names if fold(wanted) and fold(wanted) in fold(name)}
        if len({fold(name) for name in part}) == 1:
            return part
        raise SkillError(2, f"{'several names contain' if part else 'no'} {label} {wanted!r}; choose from: {', '.join(sorted(part) or names)}")
    return found


def group_of(args: argparse.Namespace) -> tuple[str | None, str | None]:
    chosen = [(name, getattr(args, name)) for name in GROUPS if getattr(args, name) is not None]
    if len(chosen) > 1:
        raise SkillError(2, "use only one of --region, --gender, --ethnicity and --equity; NZQA publishes no combinations")
    if chosen and not fold(chosen[0][1]):
        raise SkillError(2, f"--{chosen[0][0]} needs a name or 'all'")
    return chosen[0] if chosen else (None, None)


def year_span(rows: list[dict[str, str]], args: argparse.Namespace) -> tuple[int, int]:
    """The first and last year asked for, checked against every year in the file."""
    years = sorted({int(row["Academic Year"]) for row in rows})
    first = next((year for year in (args.year, args.from_year) if year is not None), years[0])
    last = next((year for year in (args.year, args.to_year) if year is not None), years[-1])
    if first > last or first < years[0] or last > years[-1]:
        raise SkillError(2, f"this file covers {years[0]} to {years[-1]}")
    return first, last


def keep_years(rows: list[dict[str, str]], span: tuple[int, int]) -> list[dict[str, str]]:
    return [row for row in rows if span[0] <= int(row["Academic Year"]) <= span[1]]


def missing_years(rows: list[dict[str, str]], span: tuple[int, int], args: argparse.Namespace, columns: tuple[str, ...], why: str = "",
                  expected: tuple[str, set[str]] | None = None) -> list[str]:
    """A warning for each series (rows alike in these columns) that lacks a year asked for.

    rows holds every year, so a series with nothing in the years asked for still shows. When no first year
    was asked for, a series is only expected from the first year it has, unless that is after the last year asked for.
    expected is the group column and every group asked for. One with no row in any year is named separately.
    """
    if not rows:
        return [f"INCOMPLETE: NZQA's file has no rows in any year for what was asked. That is not a zero.{why}"]
    held: dict[tuple[str, ...], set[int]] = {}
    for row in rows:
        held.setdefault(tuple(row[column] for column in columns), set()).add(int(row["Academic Year"]))
    def label(name: tuple[str, ...]) -> str:
        return ", ".join(f"Year {part}" if column == "Year Level" else part for column, part in zip(columns, name)) or "New Zealand"

    warnings = []
    if expected:
        at = columns.index(expected[0])
        never = sorted({(*name[:at], group, *name[at + 1:]) for name in held for group in expected[1]} - held.keys())
        if never:
            more = f"; and {len(never) - 20} more" if len(never) > 20 else ""
            warnings.append(f"INCOMPLETE: NZQA's file has no rows in any year for {'; '.join(map(label, never[:20]))}{more}. That is not a zero.{why}")
    asked_from = args.year is not None or args.from_year is not None
    gaps = []
    for name, years in sorted(held.items()):
        start = span[0] if asked_from or min(years) > span[1] else min(years)
        absent = [year for year in range(start, span[1] + 1) if year not in years]
        if absent:
            gaps.append(f"{label(name)} ({', '.join(map(str, absent))})")
    if not gaps:
        return warnings
    more = f"; and {len(gaps) - 8} more" if len(gaps) > 8 else ""
    return [*warnings, f"INCOMPLETE: NZQA's file has no rows for {'; '.join(gaps[:8])}{more}. A missing row is not a zero.{why}"]


NOT_HELD = " It can mean the subject or standard was not offered, was renamed, or had no results from that group that year."


def filter_group(rows: list[dict[str, str]], group: str | None, wanted: str | None) -> tuple[list[dict[str, str]], tuple[str, set[str]] | None]:
    """The rows for the groups asked for, with the group column and those groups' names."""
    if not group:
        return rows, None
    column = GROUPS[group][1]
    names = pick(rows, column, wanted or "", group)
    return [row for row in rows if row[column] in names], (column, names)


def group_columns(group: str | None) -> tuple[str, ...]:
    return (GROUPS[group][1],) if group else ()


def base(row: dict[str, str], group: str | None) -> dict[str, Any]:
    return {
        "academic_year": int(row["Academic Year"]),
        "group_type": group or "national",
        "group": row[GROUPS[group][1]] if group else "New Zealand",
        "small_cohort": bool(row["Cohort Warning"]),
    }


def envelope(records: list[dict[str, Any]], about: dict[str, Any], args: argparse.Namespace, group: str | None, extra: list[str]) -> dict[str, Any]:
    shown = records[: args.limit]
    warnings = [SCHOOL_NOTE, *extra]
    if any(value is None for record in shown for value in record.values()):
        warnings.append(WITHHELD_NOTE)
    if any(record["small_cohort"] for record in shown):
        warnings.append(SMALL_NOTE)
    if group in ("ethnicity", "equity"):
        warnings.append(ETHNICITY_NOTE if group == "ethnicity" else EQUITY_NOTE)
    if not records:
        warnings.append("No rows match these filters")
    if len(shown) < len(records):
        warnings.append(f"Showing {len(shown)} of {len(records)} rows; raise --limit or narrow the years")
    meta = provenance(about["url"], PUBLISHER, licence=LICENCE, latest_data=str(about["year"]))
    meta |= {
        "index_page": about["page"], "file_dated": about["published"], "total_matches": len(records),
        "returned": len(shown), "truncated": len(shown) < len(records),
        "complete": len(shown) == len(records) and not any(text.startswith("INCOMPLETE") for text in warnings), "warnings": warnings,
    }
    return result_envelope(shown, meta)


# --- commands ---------------------------------------------------------------

def attainment_record(row, group, total, level_one):
    record = {
        "qualification": row["Qualification"],
        "year_level": int(row["Year Level"]),
        **base(row, group),
        "current_year_rate_percent": percent(row["Current Year Attainment Rate"]),
        "cumulative_rate_percent": percent(row["Cumulative Year Attainment Rate"]),
        "attained_current_year": whole(row["Current Year Attainment"]),
        "attained_cumulative": whole(row["Cumulative Year Attainment"]),
        "students": whole(row[total]),
        "students_counted": "students entered for 80 or more credits" if level_one else "students enrolled",
    }
    # All three counts refer to the same cohort. Keep suppressed cells unknown.
    counts = [record[k] for k in ("attained_current_year", "attained_cumulative", "students") if record[k] is not None]
    if counts and (min(counts) < 0 or counts != sorted(counts)):
        raise ValueError("impossible attainment counts")
    for period in ("Current", "Cumulative"):
        name = f"{period} Year Attainment"
        if row[name] and row[name + " Rate"] and record["students"] is not None:
            # NZQA publishes proportions rounded to three decimal places.
            if not record["students"] or abs(int(row[name]) / record["students"] - float(row[name + " Rate"])) > 0.000500001:
                raise ValueError("rate inconsistent with count")
    return record


def cmd_attainment(args: argparse.Namespace) -> dict[str, Any]:
    group, wanted = group_of(args)
    level_one = args.level == "1"
    stem = ("Participation" if level_one else "Enrolment") + "-Qualification-Attainment-Statistics"
    if args.level in REQUIREMENTS:
        stem = "Level-1-Literacy-and-Numeracy-Attainment-Statistics"
    qualification = (QUALIFICATIONS | REQUIREMENTS)[args.level]
    total = "Total Participant Count" if level_one else "Total Student Count"
    columns = ("Year Level", "Qualification", "Typical Level Flag", "Cumulative Year Attainment Rate", "Current Year Attainment Rate", "Cumulative Year Attainment", "Current Year Attainment", total)
    rows, about = load(stem, group, columns)
    every, rows = rows, [row for row in rows if row["Qualification"] == qualification]
    if not rows:
        raise SkillError(6, f"NZQA's file no longer has {qualification}")
    span = year_span(rows, args)
    kept, expected = filter_group(every, group, wanted)
    rows = [row for row in kept if row["Qualification"] == qualification and (row["Year Level"] == str(args.year_level) if args.year_level else row["Typical Level Flag"] == "1")]
    gaps = missing_years(rows, span, args, (*group_columns(group), "Year Level"), expected=expected)
    rows = keep_years(rows, span)
    series = {}
    for row in rows:
        identity = base(row, group)
        key = (identity["group"], row["Year Level"], identity["academic_year"])
        series.setdefault(key, []).append(row)
    records = []
    for (name, level, year), copies in series.items():
        label = f"{name}, Year {level}, {qualification} ({year})"
        if any(other != copies[0] for other in copies[1:]):
            gaps.append(f"INCOMPLETE: skipped {len(copies)} conflicting rows for {label}.")
            continue
        try:
            records.append(attainment_record(copies[0], group, total, level_one))
        except ValueError:
            gaps.append(f"INCOMPLETE: skipped {len(copies)} unreadable or inconsistent row(s) for {label}.")
    if rows and not records:
        raise SkillError(6, " ".join(gaps))
    records.sort(key=lambda r: (r["group"], r["year_level"], r["academic_year"]))
    notes = ["current_year_rate: gained it that year. cumulative_rate: gained it by the end of that year. Say which one you quote"]
    if args.level in REQUIREMENTS:
        notes.append("These figures count domestic students meeting the named Level 1 requirement, including those who have yet to gain NCEA. They are not test pass rates.")
    if level_one:
        notes.append("Level 1 rates count only students entered for a full NCEA Level 1 programme (80 or more credits). Do not compare them with Levels 2 and 3, which count everyone enrolled")
    return envelope(records, about, args, group, [*gaps, *notes])


def cmd_subject(args: argparse.Namespace) -> dict[str, Any]:
    group, wanted = group_of(args)
    columns = (
        "Secondary Subject", "Level", "Provider Count", "Students Assessed in 1+ Credits", "Students Assessed in 14+ Credits",
        "Students Achieving 14+ Credits", "Assessed Count", "Not Achieved Rate", "Achieved Rate", "Merit Rate", "Excellence Rate",
    )
    rows, about = load("Subject-Attainment-Statistics", group, columns)
    names = pick(rows, "Secondary Subject", args.name, "subject")
    related: dict[str, set[int]] = {}
    for row in rows:
        if row["Secondary Subject"] not in names and fold(args.name) in fold(row["Secondary Subject"]):
            related.setdefault(row["Secondary Subject"], set()).add(int(row["Academic Year"]))
    span = year_span(rows, args)
    rows, expected = filter_group(rows, group, wanted)
    rows = [row for row in rows if row["Secondary Subject"] in names and (not args.level or row["Level"] == f"Level {args.level}")]
    gaps = missing_years(rows, span, args, ("Secondary Subject", *group_columns(group), "Level"), NOT_HELD, expected)
    rows = keep_years(rows, span)
    records = [
        {
            "subject": row["Secondary Subject"],
            "level": int(row["Level"].split()[-1]),
            **base(row, group),
            "schools_and_providers": whole(row["Provider Count"]),
            "students_assessed_any_credits": whole(row["Students Assessed in 1+ Credits"]),
            "students_assessed_14_or_more_credits": whole(row["Students Assessed in 14+ Credits"]),
            "students_achieving_14_or_more_credits": whole(row["Students Achieving 14+ Credits"]),
            "results_counted": whole(row["Assessed Count"]),
            "not_achieved_percent": percent(row["Not Achieved Rate"]),
            "achieved_percent": percent(row["Achieved Rate"]),
            "merit_percent": percent(row["Merit Rate"]),
            "excellence_percent": percent(row["Excellence Rate"]),
        }
        for row in rows
    ]
    records.sort(key=lambda r: (r["subject"], r["group"], r["level"], r["academic_year"]))
    notes = [
        "For how many students take a subject as a course, use students_assessed_14_or_more_credits; the any-credits count includes students who sat a single standard",
        "Percentages are shares of individual results, not of students",
    ]
    if related:
        listed = "; ".join(f"{name} ({min(span)}-{max(span)})" for name, span in sorted(related.items()))
        notes.append(f"Similar subject names in this file: {listed}. NZQA has renamed and merged subjects, so check these before calling a change a rise or fall")
    return envelope(records, about, args, group, [*gaps, *notes])


def cmd_scholarship(args: argparse.Namespace) -> dict[str, Any]:
    group, wanted = group_of(args)
    columns = ("Subject", "Outstanding Scholarship Rate", "Scholarship Rate", "No Award Rate", "Outstanding Scholarship Count", "Scholarship Count", "No Award Count", "Total Assessed Result Count", "Total Student Count")
    rows, about = load("Scholarship-Attainment-Statistics", group, columns)
    names = pick(rows, "Subject", args.name, "subject")
    span = year_span(rows, args)
    rows, expected = filter_group(rows, group, wanted)
    rows = [row for row in rows if row["Subject"] in names]
    gaps = missing_years(rows, span, args, ("Subject", *group_columns(group)), NOT_HELD, expected)
    rows = keep_years(rows, span)
    records = [
        {
            "subject": row["Subject"],
            **base(row, group),
            "outstanding_scholarship_percent": percent(row["Outstanding Scholarship Rate"]),
            "scholarship_percent": percent(row["Scholarship Rate"]),
            "no_award_percent": percent(row["No Award Rate"]),
            "outstanding_scholarships": whole(row["Outstanding Scholarship Count"]),
            "scholarships": whole(row["Scholarship Count"]),
            "no_award": whole(row["No Award Count"]),
            "results_assessed": whole(row["Total Assessed Result Count"]),
            "students_entered": whole(row["Total Student Count"]),
        }
        for row in rows
    ]
    records.sort(key=lambda r: (r["subject"], r["group"], r["academic_year"]))
    return envelope(records, about, args, group, [*gaps, "Percentages are of results assessed. More students enter than sit, so students_entered is larger"])


def cmd_standard(args: argparse.Namespace) -> dict[str, Any]:
    columns = (
        "Secondary Subject", "Domain", "Standard Number", "Standard Version", "Assessment Type", "Standard Type", "Level", "Credits",
        "Not Achieved Result Rate", "Achieved Result Rate", "Merit Result Rate", "Excellence Result Rate", "Total Assessed Result Count", "Total Student Count",
    )
    rows, about = load("Standard-Attainment-Statistics", None, columns)
    span = year_span(rows, args)
    every = [row for row in rows if row["Standard Number"] == str(args.number)]
    gaps = missing_years(every, span, args, ("Standard Number",), NOT_HELD)
    rows = keep_years(every, span)
    if not rows:
        raise SkillError(2, f"no results for standard {args.number} in these years. Check the number with NZQA, or widen the years")
    records = [
        {
            "standard": int(row["Standard Number"]),
            "version": int(row["Standard Version"]),
            "subject": row["Secondary Subject"],
            "domain": row["Domain"],
            "type": row["Standard Type"],
            "assessment": row["Assessment Type"],
            "level": int(row["Level"].split()[-1]),
            "credits": whole(row["Credits"]),
            **base(row, None),
            "not_achieved_percent": percent(row["Not Achieved Result Rate"]),
            "achieved_percent": percent(row["Achieved Result Rate"]),
            "merit_percent": percent(row["Merit Result Rate"]),
            "excellence_percent": percent(row["Excellence Result Rate"]),
            "results_assessed": whole(row["Total Assessed Result Count"]),
            "students_entered": whole(row["Total Student Count"]),
        }
        for row in rows
    ]
    records.sort(key=lambda r: (r["academic_year"], r["version"]))
    return envelope(records, about, args, None, [*gaps, "A standard can have more than one version in a year. Add results_assessed across versions, not percentages; students_entered may count a student once per version"])


def cmd_files(args: argparse.Namespace) -> dict[str, Any]:
    year, page, links = csv_links(args.year)
    records = [{"file": link.rsplit("/", 1)[-1], "url": link} for link in links]
    meta = provenance(page, PUBLISHER, licence=LICENCE, latest_data=str(year))
    meta |= {"total_matches": len(records), "returned": len(records), "truncated": False, "warnings": [SCHOOL_NOTE, "Rates in the CSV files are proportions: 0.72 means 72%"]}
    return result_envelope(records, meta)


# --- output -----------------------------------------------------------------

def show(command: str, data: dict[str, Any]) -> None:
    meta = data["meta"]
    print(f"{meta['returned']} of {meta['total_matches']} rows")
    pct = lambda value: "withheld" if value is None else f"{value}%"  # noqa: E731
    for r in data["results"]:
        flag = " (small group)" if r.get("small_cohort") else ""
        if command == "files":
            print(f"{r['file']}\n  {r['url']}")
        elif command == "attainment":
            print(f"{r['academic_year']} {r['group']}, Year {r['year_level']} {r['qualification']}: {pct(r['current_year_rate_percent'])} that year, {pct(r['cumulative_rate_percent'])} cumulative, of {r['students']} {r['students_counted']}{flag}")
        elif command == "subject":
            print(f"{r['academic_year']} {r['group']}, {r['subject']} Level {r['level']}: {r['students_assessed_14_or_more_credits']} students (14+ credits), {r['students_assessed_any_credits']} any credits; N {pct(r['not_achieved_percent'])} A {pct(r['achieved_percent'])} M {pct(r['merit_percent'])} E {pct(r['excellence_percent'])}{flag}")
        elif command == "scholarship":
            print(f"{r['academic_year']} {r['group']}, {r['subject']}: Scholarship {pct(r['scholarship_percent'])}, Outstanding {pct(r['outstanding_scholarship_percent'])}, of {r['results_assessed']} results{flag}")
        else:
            print(f"{r['academic_year']} {r['standard']} v{r['version']} ({r['subject']}, Level {r['level']}, {r['credits']} credits, {r['assessment'].lower()}): N {pct(r['not_achieved_percent'])} A {pct(r['achieved_percent'])} M {pct(r['merit_percent'])} E {pct(r['excellence_percent'])} of {r['results_assessed']} results{flag}")
    print()
    for warning in meta["warnings"]:
        print(f"! {warning}")
    print(f"Source: {meta['source_url']} | {meta['publisher']} | data to {meta['latest_data']} | retrieved {meta['retrieved_at']}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="NCEA, University Entrance and Scholarship statistics")
    sub = parser.add_subparsers(dest="command", required=True)

    def years(p: argparse.ArgumentParser) -> None:
        p.add_argument("--year", type=int, help="one academic year")
        p.add_argument("--from", dest="from_year", type=int, metavar="YEAR")
        p.add_argument("--to", dest="to_year", type=int, metavar="YEAR")
        p.add_argument("--limit", type=int, default=200, help="maximum rows")

    def groups(p: argparse.ArgumentParser) -> None:
        for name in GROUPS:
            p.add_argument(f"--{name}", metavar="NAME", help=f"one {name}, or 'all'")

    p = sub.add_parser("attainment", help="NCEA Level 1-3, literacy, numeracy and University Entrance rates")
    p.add_argument("--level", choices=sorted(QUALIFICATIONS | REQUIREMENTS), required=True, help="qualification or Level 1 requirement")
    p.add_argument("--year-level", type=int, choices=(11, 12, 13), help="school year (default: the usual one for the qualification)")
    groups(p)
    years(p)
    p.set_defaults(func=cmd_attainment)
    p = sub.add_parser("subject", help="students and results in one subject")
    p.add_argument("name")
    p.add_argument("--level", type=int, choices=(1, 2, 3))
    groups(p)
    years(p)
    p.set_defaults(func=cmd_subject)
    p = sub.add_parser("scholarship", help="New Zealand Scholarship results in one subject")
    p.add_argument("name", help="subject, or 'all'")
    groups(p)
    years(p)
    p.set_defaults(func=cmd_scholarship)
    p = sub.add_parser("standard", help="results for one achievement or unit standard")
    p.add_argument("number", type=int)
    years(p)
    p.set_defaults(func=cmd_standard)
    p = sub.add_parser("files", help="links to every NZQA statistics file for a year")
    p.add_argument("--year", type=int)
    p.set_defaults(func=cmd_files)
    for command in sub.choices.values():
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        if getattr(args, "limit", 1) < 1:
            raise SkillError(2, "--limit must be at least 1")
        first, last = getattr(args, "from_year", None), getattr(args, "to_year", None)
        if getattr(args, "year", None) is not None and (first is not None or last is not None):
            raise SkillError(2, "use --year, or --from and --to, not both")
        if first is not None and last is not None and first > last:
            raise SkillError(2, "--from must not be after --to")
        try:
            data = args.func(args)
        except (ValueError, IndexError) as exc:  # a figure that is not a number
            raise SkillError(6, f"NZQA's file has a value this tool cannot read: {exc}") from exc
    except SkillError as exc:
        if "--json" in argv:
            print(json.dumps(error_envelope(exc.code, str(exc), provenance(INDEX, PUBLISHER), retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nzqa-ncea-stats: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        show(args.command, data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
