#!/usr/bin/env python3
"""Published StudyLink Student Loan limits for New Zealand."""
from __future__ import annotations

import re
import sys
from datetime import date

import studylink
from studylink import ArgumentParser, Gather, SourceError, plain, rule_sections, run, show_sections

LOAN = "/products/a-z-products/student-loan/"
SOURCE_URL = "https://www.studylink.govt.nz/products/a-z-products/student-loan/index.html"
PAGES = {
    "overview": LOAN + "index.html",
    "living-costs": LOAN + "living-costs.html",
    "course-related-costs": LOAN + "course-related-costs.html",
    "compulsory-fees": LOAN + "course-fees.html",
    "efts": LOAN + "how-many-loans-you-can-get.html",
}
FIRST_NOTICE = 2025  # the oldest adjustment notice StudyLink still lists
NO_CAP = "No dollar limit is published here: the education provider tells StudyLink what the fees are."

# component, what it is, page, section heading it must stand in, wording, unit, per
LIMITS = [
    ("living-costs", "Living costs, maximum", "living-costs", "What you can get",
     r"you can get up to \$([\d,.]*\d) a week for living costs", "NZD", "week"),
    ("course-related-costs", "Course-related costs (books, stationery, computer), maximum", "course-related-costs",
     "What you can get", r"up to \$([\d,.]*\d) in course-related costs per student loan account", "NZD",
     "Student Loan account (generally 52 weeks)"),
    ("compulsory-fees", "Compulsory course fees", "compulsory-fees", "What you can get",
     r"your education provider will tell us how much your compulsory course fees are()", None, None),
    ("compulsory-fees", "Compulsory course fees for fixed wing or helicopter pilot training, maximum",
     "compulsory-fees", "What you can get", r"maximum you can get is \$([\d,.]*\d) per 1 efts", "NZD",
     "1 EFTS of the course"),
    ("compulsory-fees", "Smallest course when studying less than 32 weeks", "compulsory-fees", "Who can get it",
     r"less than 32 weeks, your course needs to have at least ([\d.]*\d) efts", "EFTS", "course"),
    ("establishment-fee", "Establishment fee, added to the loan balance", "overview",
     "You'll be charged an establishment fee", r"one-off establishment fee of \$([\d,.]*\d)", "NZD", "one-off"),
    ("efts", "Study a loan can cover, usual lifetime limit", "efts", None,
     r"student loans to pay for up to ([\d.]*\d) efts of study", "EFTS", "lifetime, counting loans since 2010"),
    ("efts", "Extension to finish a postgraduate qualification, maximum extra", "efts",
     "Postgraduate qualification", r"up to an extra ([\d.]*\d) efts", "EFTS", "lifetime extension"),
    ("efts", "Extension for Bachelor of Dental Surgery with Honours at Otago, maximum extra", "efts",
     "Dental Surgery", r"up to an extra ([\d.]*\d) efts", "EFTS", "lifetime extension"),
    ("efts", "Extension for a long undergraduate qualification, maximum extra", "efts",
     "Long undergraduate qualification", r"up to an extra ([\d.]*\d) efts", "EFTS", "lifetime extension"),
    ("efts", "Extension for a doctorate, maximum extra", "efts", "Doctorate",
     r"up to an extra ([\d.]*\d) efts", "EFTS", "lifetime extension"),
    ("efts", "Study load of the course, maximum", "overview", "Your course",
     r"no more than ([\d.]*\d) efts a year", "EFTS", "year"),
]
COMPONENTS = list(dict.fromkeys(row[0] for row in LIMITS))
# Where the page states what narrows a limit. Its lines are returned beside the figure, word for word.
CONDITIONS = {"Living costs, maximum": "Getting a Student Allowance"}
# The overview repeats two of the figures. A difference means one page is out of date.
REPEATED = {"living-costs": r"living costs \(up to \$([\d,.]*\d) a week\)",
            "course-related-costs": r"course-related costs \(up to \$([\d,.]*\d) "}


def number(text: str) -> int | float:
    value = float(text.replace(",", ""))
    return int(value) if value.is_integer() else value


def find(page, heading: str | None, wording: str):
    """The figure and its sentence, or None when the page no longer says it."""
    for section in page.sections:
        last = section["path"][-1] if section["path"] else None
        if (heading is None and last) or (heading and plain(last or "") != plain(heading)):
            continue
        for line in section["lines"]:
            match = re.search(wording, plain(line))
            if match:
                return match[1], line.strip(" -"), " > ".join(section["path"]) or None
    return None


def restrictions(page) -> list[str]:
    """Who is limited to part of the loan, in the overview's words."""
    section = page.section("What you can get")
    lines = (section or {"lines": []})["lines"]
    # Everything but the full-time list, so that a reworded restriction is still passed on.
    return [line for line in lines if not re.match(r" *- |if you(?:'re| are) studying full-time", plain(line))]


def notice_path(year: int) -> str:
    return f"/about-studylink/news/{year}/changes-to-payments-from-1-april-{year}.html"


def last_adjustment(today: date) -> int:
    return today.year if today >= date(today.year, 4, 1) else today.year - 1


def adjustment(page, year: int) -> dict:
    """The living costs maximum in one 1 April notice."""
    rows = [row for section in page.sections for table in section["tables"] for row in table
            if plain(row[0]).startswith("student loan living cost component")]
    amounts = [re.search(r"\$([\d,.]*\d)", " ".join(row[1:])) for row in rows]
    if len(rows) != 1 or not amounts[0] or f"1 april {year}" not in plain(page.title):
        raise SourceError(6, f"{page.url} no longer gives one living costs maximum from 1 April {year}")
    return {"component": "living-costs", "what": "Living costs, maximum", "amount": number(amounts[0][1]), "unit": "NZD",
            "per": "week", "effective_from": f"{year}-04-01", "wording": " | ".join(filter(None, rows[0])),
            "published": page.published, "source_url": page.url, "page_modified": page.modified}


def limits(args):
    wanted = args.component or COMPONENTS
    gather, results, missing, warnings = Gather(), [], [], []
    for component, what, key, heading, wording, unit, per in LIMITS:
        if component not in wanted:
            continue
        page = gather.get(PAGES[key])
        if page is None:
            missing.append(f"{what} (its page could not be read)")
            continue
        found = find(page, heading, wording)
        if not found:
            missing.append(f"{what} (the wording of {page.url} has changed, read the page)")
            continue
        figure, sentence, section = found
        entry = {"component": component, "what": what, "amount": number(figure) if figure else None, "unit": unit,
                 "per": per, "wording": sentence, "section": section, "source_url": page.url,
                 "page_modified": page.modified}
        if not figure:
            entry["note"] = NO_CAP
        conditions = page.section(CONDITIONS.get(what) or (heading if per == "lifetime extension" else ""))
        if conditions:
            entry["conditions"] = [line for line in conditions["lines"] if line != sentence]
        results.append(entry)
    if not results:
        if gather.failures:
            gather.stop()
        raise SourceError(6, "StudyLink's wording has changed and no limit could be read: " + "; ".join(missing))
    extra: dict = {}
    if set(wanted) & {"living-costs", "course-related-costs", "compulsory-fees"}:
        overview = gather.get(PAGES["overview"])
        if overview:
            check_repeats(results, overview, warnings)
            extra["restrictions"] = restrictions(overview)
        if not extra.get("restrictions"):
            missing.append("Who can get only part of the loan (age, part-time, benefit)")
    for entry in results:
        if entry["what"] == "Living costs, maximum":
            confirm(entry, gather, warnings)
    extra.update(source_url=results[0]["source_url"] if len({r["source_url"] for r in results}) == 1 else SOURCE_URL,
                 total=len(results), partial=bool(missing or gather.failures), warnings=warnings, missing=missing,
                 unavailable=gather.report())
    dates = [r["page_modified"] for r in results if r["page_modified"]]
    if dates:
        extra["latest_data"] = max(dates)
    return results, extra


def check_repeats(results, overview, warnings) -> None:
    for component, wording in REPEATED.items():
        entry = next((r for r in results if r["component"] == component), None)
        said = find(overview, "What you can get", wording)
        if entry and said and number(said[0]) != entry["amount"]:
            warnings.append(f"StudyLink's pages disagree on {component}: ${entry['amount']} on {entry['source_url']} "
                            f"(changed {entry['page_modified']}), ${said[0]} on {overview.url} "
                            f"(changed {overview.modified}).")


def confirm(entry, gather, warnings) -> None:
    """Date the living costs figure from the latest 1 April notice."""
    year = last_adjustment(studylink.today())
    entry["effective_from"] = None
    page = gather.get(notice_path(year))
    if page is None:
        warnings.append(f"The 1 April {year} notice could not be read, so the start date of the living costs figure "
                        "is not confirmed.")
        return
    try:
        notice = adjustment(page, year)
    except SourceError as exc:
        warnings.append(f"The start date of the living costs figure is not confirmed: {exc}")
        return
    if notice["amount"] == entry["amount"]:
        entry.update(effective_from=notice["effective_from"], effective_from_source=page.url)
    else:
        warnings.append(f"The living costs page says ${entry['amount']} but the 1 April {year} notice says "
                        f"${notice['amount']}: {page.url}")


def adjust(args):
    newest = studylink.today().year
    year = args.year or last_adjustment(studylink.today())
    if not FIRST_NOTICE <= year <= newest:
        raise SourceError(2, f"--year must be {FIRST_NOTICE} to {newest}")
    try:
        page = studylink.fetch(notice_path(year))
    except SourceError as exc:
        if exc.code == 6 and "HTTP 404" in str(exc) and year > last_adjustment(studylink.today()):
            raise SourceError(5, f"StudyLink has not published a 1 April {year} notice at {studylink.BASE + notice_path(year)}") from exc
        raise
    entry = adjustment(page, year)
    entry["about"] = [line.removeprefix("- ") for _, line in page.lines() if re.search(r"consumers? price index", plain(line))]
    extra = {"source_url": page.url, "total": 1}
    if page.modified:
        extra["latest_data"] = page.modified
    return [entry], extra


def rules(args):
    page = studylink.fetch(PAGES[args.page])
    results = rule_sections(page, args.find)
    if not results and not rule_sections(page):
        raise SourceError(6, f"{page.url} no longer has any text to read")
    extra = {"source_url": page.url, "total": len(results)}
    if page.modified:
        extra["latest_data"] = page.modified
    if not results:
        extra["warnings"] = [f"No section of this page mentions '{args.find}'."]
    return results, extra


def money(entry) -> str:
    if entry["amount"] is None:
        return entry["note"]
    figure = f"${entry['amount']:,.2f}".replace(".00", "") if entry["unit"] == "NZD" else f"{entry['amount']} EFTS"
    return figure + (", one-off" if entry["per"] == "one-off" else f" per {entry['per']}")


def show(args, results, meta) -> None:
    if args.command == "rules":
        show_sections(results)
        return
    for entry in results:
        print(f"{entry['what']}: {money(entry)}")
        if entry.get("effective_from"):
            print(f"  In force from {entry['effective_from']}")
        print(f"  \"{entry['wording']}\"")
        for line in entry.get("conditions", []):
            print(f"    {line}")
        print(f"  {entry['source_url']} (page last changed {entry['page_modified']})")
    for line in [*meta.get("restrictions", []), *(results[0].get("about", []) if results else [])]:
        print(f"- {line.removeprefix('- ')}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="StudyLink Student Loan limits (New Zealand)", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("limits", help="the published maximum amounts and EFTS limits", allow_abbrev=False)
    one.add_argument("--component", action="append", choices=COMPONENTS, help="only this part of the loan; repeatable")
    two = sub.add_parser("adjustment", help="the living costs maximum set on 1 April", allow_abbrev=False)
    two.add_argument("--year", type=int, help=f"year of the 1 April notice, from {FIRST_NOTICE}")
    three = sub.add_parser("rules", help="the wording of one Student Loan page", allow_abbrev=False)
    three.add_argument("page", choices=list(PAGES))
    three.add_argument("--find", help="only the sections that mention this phrase")
    for command in (one, two, three):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    for command, action in ((one, limits), (two, adjust), (three, rules)):
        command.set_defaults(action=action)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser(), lambda args: args.action(args), show, SOURCE_URL)


if __name__ == "__main__":
    sys.exit(main())
