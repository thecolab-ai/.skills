#!/usr/bin/env python3
"""MSD's published timetable for its benefit and housing statistics."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-msd-release-calendar"
ROOT = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/"
INDEX = ROOT + "index.html"
HOSTS = ("www.msd.govt.nz",)
PUBLISHER = "Ministry of Social Development"
LICENCE = "CC BY 4.0 (https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html)"
SERIES = {
    "benefits-monthly": ("Monthly Benefits Update", "month", ROOT + "monthly-reporting/", r"monthly benefits update"),
    "housing-monthly": ("Monthly Housing Update", "month", ROOT + "housing/monthly-housing-reporting.html", r"monthly housing update"),
    "benefits-quarterly": ("Benefit Fact Sheets", "quarter", ROOT + "benefit/index.html", r"benefit fact sheets snapshot|national level data tables"),
}
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def month_year(text: str) -> tuple[int, int] | None:
    """'December 2026' or '2026-12' as (2026, 12)."""
    named = re.fullmatch(r"([A-Za-z]{3,9}) (20\d\d)", base.clean(text))
    if named and base.month_number(named[1]):
        return int(named[2]), base.month_number(named[1])
    numbered = re.fullmatch(r"(20\d\d)-(0[1-9]|1[0-2])", text.strip())
    return (int(numbered[1]), int(numbered[2])) if numbered else None


def label(when: tuple[int, int]) -> str:
    return f"{base.MONTHS[when[1] - 1].title()} {when[0]}"


def modified(page: Any) -> str | None:
    for node in page.find("meta[name]"):
        if node.get("name").lower() == "dc.date.modified":
            found = re.match(r"20\d\d-\d\d-\d\d", node.get("content")) or None
            day = base.long_date(node.get("content"))
            return found[0] if found else day.isoformat() if day else None
    return None


def timetable(page: Any) -> list[list[str]]:
    """The first table after the 'Release timetable' heading, before any other main heading."""
    seen = False
    for node in page.root.walk():
        if node.tag == "h2":
            if seen:
                break
            seen = base.plain(base.words(node)) == "release timetable"
        elif seen and node.tag == "table":
            return [row for row in base.grid(node) if any(row)]
    raise SkillError(6, "The 'Release timetable' table is missing")


def read(key: str) -> dict[str, Any]:
    name, period_type, url, files = SERIES[key]
    page = base.fetch_page(url, HOSTS)
    rows = timetable(page)
    if not rows or len(rows[0]) != 2 or base.plain(rows[0][1]) != "published" or base.plain(rows[0][0]) not in ("month", "month end", "quarter end"):
        raise SkillError(6, "The release timetable has different columns")
    entries, warnings, skipped = [], [], 0
    for row in rows[1:]:
        period, day = month_year(row[0]), base.long_date(row[1]) if len(row) == 2 else None
        if not period or not day:
            skipped += 1
            warnings.append(f"{name}: skipped a timetable row that could not be read: {' | '.join(row)[:80]!r}")
            continue
        weekday = re.match(r"[A-Za-z]+(?=,)", row[1])
        if weekday and weekday[0].lower() != DAYS[day.weekday()]:
            warnings.append(f"{name}: MSD gives {row[1]!r}, but that date is a {DAYS[day.weekday()].title()}")
        if (day.year, day.month) < period:
            warnings.append(f"{name}: the date given for {row[0]} is before the end of that {period_type}")
        entries.append({"series": name, "reporting_period": label(period), "period_type": period_type, "scheduled_date": day.isoformat(),
                        "weekday": DAYS[day.weekday()].title(), "date_passed": day < base.today(), "url": url, "_period": period, "_series": key})
    out = [when for node in page.find("a[href]") if re.search(files, text := base.plain(base.words(node)))
           for found in re.findall(r"([a-z]+ 20\d\d)", text) if (when := month_year(found))]
    if not out:
        warnings.append(f"{name}: the page does not show which {period_type} is out now")
    return {"entries": entries, "warnings": warnings, "skipped": skipped, "modified": modified(page),
            "latest": max(out, default=None), "name": name, "url": url, "period_type": period_type}


def gather(wanted: str | None) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Each series that could be read. One that cannot be read does not hide the others."""
    found, warnings, last = {}, [], None
    for key in [wanted] if wanted else SERIES:
        try:
            found[key] = read(key)
            warnings += found[key]["warnings"]
        except SkillError as exc:
            last = exc
            warnings.append(f"{SERIES[key][0]} is missing from this answer: {exc}")
    if not found:
        raise last
    return found, warnings


def answer(rows: list[dict[str, Any]], found: dict[str, dict[str, Any]], warnings: list[str], wanted: str | None, empty: str = "") -> Answer:
    missing = (1 if wanted else len(SERIES)) - len(found)
    return Answer([{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
                  source_url=next(iter(found.values()))["url"] if len(found) == 1 else INDEX,
                  latest_data=max((f["modified"] for f in found.values() if f["modified"]), default=None),
                  latest_data_means="date MSD last changed the page", warnings=warnings,
                  skipped=sum(f["skipped"] for f in found.values()) + missing, timetable_ends={f["name"]: f["entries"][-1]["reporting_period"] if f["entries"] else None for f in found.values()},
                  notice="Dates only. MSD gives no time of day, and a scheduled date can change.", empty=empty or "MSD lists no scheduled releases.")


def wanted_month(value: str | None, option: str) -> tuple[int, int] | None:
    if value is None:
        return None
    found = month_year(value)
    if not found:
        raise SkillError(2, f"{option} {value!r} is not a month and year such as 'December 2026' or 2026-12")
    return found


def schedule(args: Any) -> Answer:
    period, month = wanted_month(args.period, "--period"), wanted_month(args.published_in, "--published-in")
    found, warnings = gather(args.series)
    everything = [entry for series in found.values() for entry in series["entries"]]
    rows = [e for e in everything if (not period or e["_period"] == period) and (not month or e["scheduled_date"][:7] == "%d-%02d" % month)]
    rows.sort(key=lambda r: (r["scheduled_date"], r["series"]))
    cover = "; ".join(f"{f['name']}: out now {label(f['latest']) if f['latest'] else 'unknown'}, timetable lists "
                      + (", ".join(e["reporting_period"] for e in f["entries"]) or "nothing") for f in found.values())
    return answer(rows, found, warnings, args.series, f"No listed release matches. {cover}. MSD removes past releases and adds later ones over time.")


def latest(args: Any) -> Answer:
    found, warnings = gather(args.series)
    rows = []
    for series in found.values():
        # A period that is already out may still be listed on its release day. One past its date and not out is late.
        waiting = [e for e in series["entries"] if not series["latest"] or e["_period"] > series["latest"]]
        ahead = sorted((e for e in waiting if not e["date_passed"]), key=lambda e: e["scheduled_date"])
        overdue = [e for e in waiting if e["date_passed"]] if series["latest"] else []
        warnings += [f"{series['name']}: {e['reporting_period']} was scheduled for {e['scheduled_date']}, but MSD's page does not show it as out"
                     for e in overdue]
        rows.append({"series": series["name"], "period_type": series["period_type"],
                     "out_now": label(series["latest"]) if series["latest"] else None,
                     "overdue_reporting_period": overdue[0]["reporting_period"] if overdue else None,
                     "next_reporting_period": ahead[0]["reporting_period"] if ahead else None,
                     "next_scheduled_date": ahead[0]["scheduled_date"] if ahead else None,
                     "page_changed": series["modified"], "url": series["url"]})
    return answer(rows, found, warnings, args.series)


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="MSD benefit and housing statistics release timetable")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("schedule", schedule, "scheduled release dates"), ("latest", latest, "what is out now and what is next, for each series")):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.add_argument("--series", choices=list(SERIES), help="one series. Default: all three")
        if name == "schedule":
            command.add_argument("--period", help="month or quarter end the figures are for, such as 'December 2026' or 2026-12")
            command.add_argument("--published-in", help="month of publication, such as 'January 2027' or 2027-01")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=INDEX, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
