#!/usr/bin/env python3
"""StudyLink application dates, holiday pay dates and income declaration deadlines (New Zealand)."""
from __future__ import annotations

import re
import sys
from datetime import date

import studylink
from notices import DATE, HOLIDAYS, NEWS, Dates, listing, read_notice
from studylink import ArgumentParser, Gather, SourceError, clean, plain, rule_sections, run, show_sections

INDEX = NEWS + "index.html"
SOURCE_URL = studylink.BASE + INDEX
WHEN_TO_APPLY = {"Student Loan": "/products/a-z-products/student-loan/index.html",
                 "Student Allowance": "/products/a-z-products/student-allowance/index.html"}
DECLARING = {
    "Student Allowance": "/in-study/income/how-income-affects-student-allowance.html",
    "Jobseeker Support Student Hardship and Emergency Benefit":
        "/in-study/income/income-for-jobseeker-support-student-hardship.html",
}
APPLY_TITLES = re.compile(r"season queries|apply by|applying by|when to apply|apply now|get your application in")
APPLY_BY = re.compile(rf"\bappl(?:y|ying) by ({DATE})", re.I)


def archive(year: int | None) -> tuple[list[dict], int, list[int], object]:
    """The current news list, or one year's archive."""
    front = studylink.fetch(INDEX)
    items, bad, years = listing(front)
    if year is None:
        return items, bad, years, front
    if year not in years:
        raise SourceError(2, f"StudyLink's news archive has no {year}. It lists: {', '.join(map(str, years))}")
    page = studylink.fetch(f"{NEWS}index-{year}.html")
    items, bad, _ = listing(page)
    return items, bad, years, page


def path_of(url: str) -> str | None:
    """The path of a StudyLink news page, or None for a link to anything else."""
    path = url.removeprefix(studylink.BASE)
    return path if path.startswith(NEWS) and path.endswith(".html") else None


def unread(bad: int) -> list[str]:
    return [f"{bad} entries of the news list could not be read"] if bad else []


def notices(args):
    items, bad, years, page = archive(args.year)
    extra = {"source_url": page.url, "list": str(args.year) if args.year else "current", "archive_years": years,
             "total": len(items), "partial": bool(bad), "warnings": unread(bad),
             "latest_data": max(item["published"] for item in items)}
    return items, extra


def holidays(args):
    items, bad, years, page = archive(args.year)
    lists = [page.url]
    warnings = unread(bad)
    wanted = [i for i in items if i["holidays"] and (not args.holiday or args.holiday in i["holidays"])]
    if args.holiday and args.year is None and not wanted:
        if not years:
            raise SourceError(6, "The news page no longer links to the yearly archives")
        latest = max(int(item["published"][:4]) for item in items)
        for year in range(max(latest, years[0]), years[-1] - 1, -1):
            if year not in years:
                raise SourceError(6, f"StudyLink's news page is missing the {year} archive link")
            items, bad, _, page = archive(year)
            lists.append(page.url)
            warnings += unread(bad)
            wanted = [i for i in items if args.holiday in i["holidays"]]
            if wanted:
                break
    gather, results, seen = Gather(), [], set()
    for item in sorted(wanted, key=lambda i: i["published"], reverse=True):
        path = path_of(item["url"])
        if not path:
            warnings.append(f"'{item['title']}' links to a page this skill does not open: {item['url']}")
            continue
        found = gather.get(path, within=NEWS)
        if not found or found.url in seen:
            continue
        seen.add(found.url)
        try:
            results.append(read_notice(found, item["published"]))
        except SourceError as exc:
            gather.failures.append((found.url, exc))
    if not results and (wanted or warnings):
        if gather.failures:
            gather.stop()
        raise SourceError(6, "; ".join(warnings))
    partial = bool(warnings or gather.failures or any(r["not_read"] for r in results))
    if not results:
        where = f"the {args.year} archive" if args.year else "any news list" if args.holiday else "the current news page"
        warnings.append(f"StudyLink has no {args.holiday or 'holiday'} notice in {where}. "
                        "It publishes one before each public holiday.")
    extra = {"source_url": results[0]["source_url"] if len(results) == 1 else page.url, "lists_read": lists,
             "archive_years": years, "total": len(results),
             "partial": partial, "warnings": warnings,
             "unavailable": gather.report()}
    if results:
        extra["latest_data"] = max(r["published"] for r in results)
    return results, extra


def application_date(found, listed: str) -> dict | None:
    """The section of a notice that gives StudyLink's 'apply by' date."""
    for section in found.sections:
        match = next((m for line in section["lines"] if (m := APPLY_BY.search(clean(line)))), None)
        if match:
            text = plain(" ".join(section["lines"]))
            published = found.published or listed
            return {"apply_by": Dates(date.fromisoformat(published)).item(match[1]),
                    "is_deadline": False if re.search(r"is not a deadline", text) else None,
                    "every_year": "each year" in text or "every year" in text, "wording": section["lines"],
                    "section": " > ".join(section["path"]) or None, "notice": found.title, "published": published,
                    "source_url": found.url, "page_modified": found.modified}
    return None


def apply_date(args):
    items, bad, years, page = archive(None)
    warnings, gather, entry, refused = unread(bad), Gather(), None, []
    lists = [None, *years]
    while entry is None and lists:
        year = lists.pop(0)
        if year:
            items, bad, _, page = archive(year)
            warnings += unread(bad)
        for item in sorted(items, key=lambda i: i["published"], reverse=True):
            path = path_of(item["url"]) if APPLY_TITLES.search(plain(item["title"])) else None
            found = gather.get(path, within=NEWS) if path else None
            entry = application_date(found, item["published"]) if found else None
            if entry:
                break
            if path and not found and item["title"] not in refused:
                refused.append(item["title"])
    if entry is None and refused:  # the date may stand in a notice that was not read, so this is not "no date"
        gather.stop()
    if refused:
        warnings.append(f"A newer notice could not be read, so a newer date may exist: {'; '.join(refused)}")
    rule = []
    for product, path in WHEN_TO_APPLY.items():
        found = gather.get(path)
        section = found.section("When to apply") if found else None
        if section and section["lines"]:
            rule.append({"product": product, "wording": section["lines"], "source_url": found.url,
                         "page_modified": found.modified})
        elif found:
            warnings.append(f"{found.url} no longer has a 'When to apply' section")
    if entry is None and not rule:
        if gather.failures:
            gather.stop()
        raise SourceError(6, "StudyLink's notices and product pages no longer say when to apply")
    partial = bool(warnings or gather.failures or entry is None)
    if entry is None:
        warnings.append("No StudyLink notice that this skill can find gives an 'apply by' date. "
                        "That does not show that there is none: see when_to_apply and the news page.")
    elif (studylink.today() - date.fromisoformat(entry["published"])).days > 300:
        warnings.append(f"The newest notice with an 'apply by' date is from {entry['published']}, for an earlier intake.")
    extra = {"source_url": entry["source_url"] if entry else SOURCE_URL, "when_to_apply": rule,
             "total": 1 if entry else 0, "partial": partial, "warnings": warnings, "unavailable": gather.report()}
    if entry:
        extra["latest_data"] = entry["published"]
    return [entry] if entry else [], extra


def usual(args):
    gather, results, missing = Gather(), [], []
    for payment, path in DECLARING.items():
        page = gather.get(path)
        section = page.section("How to tell us") if page else None
        if section and any("sunday" in plain(line) for line in section["lines"]):
            results.append({"payment": payment, "wording": section["lines"], "source_url": page.url,
                            "page_modified": page.modified})
        elif page:
            missing.append(f"{payment}: {page.url} no longer gives the usual day for declaring income")
    if not results:
        if gather.failures:
            gather.stop()
        raise SourceError(6, "; ".join(missing))
    return results, {"source_url": results[0]["source_url"], "total": len(results),
                     "partial": bool(missing or gather.failures), "missing": missing, "unavailable": gather.report(),
                     "latest_data": max(filter(None, (r["page_modified"] for r in results)), default=None),
                     "warnings": ["A holiday notice can bring this forward. See the holidays command."]}


def read(args):
    match = re.fullmatch(rf"(?:{re.escape(studylink.BASE)})?(?:{NEWS})?(20\d\d/[A-Za-z0-9_-]+)(?:\.html)?", args.notice.strip())
    if not match:
        raise SourceError(2, "give a StudyLink news address, or its last part such as 2026/summer-season-queries")
    try:
        page = studylink.fetch(f"{NEWS}{match[1]}.html", within=NEWS)
    except SourceError as exc:
        if "HTTP 404" in str(exc):
            raise SourceError(2, f"StudyLink has no notice at {studylink.BASE}{NEWS}{match[1]}.html. "
                                 "Use the notices command for the addresses.") from exc
        raise
    results = rule_sections(page)
    if not results:
        raise SourceError(6, f"{page.url} no longer has any text to read")
    return results, {"source_url": page.url, "title": page.title, "total": len(results), "published": page.published,
                     "latest_data": page.modified or page.published}


def label(item: dict) -> str:
    return f"{item['printed']} ({item['date'] or 'year not worked out'})"


def show(args, results, meta) -> None:
    if args.command == "read":
        print(f"{meta['title']}, published {meta['published'] or 'on an unknown date'}")
        show_sections(results)
    elif args.command == "notices":
        for item in results:
            print(f"{item['published']}  {item['title']}\n            {item['url']}")
    elif args.command == "usual":
        for item in results:
            print(f"{item['payment']} ({item['source_url']}, page last changed {item['page_modified']})")
            print("\n".join("  " + line for line in item["wording"]))
    elif args.command == "apply-date":
        for item in results:
            what = "StudyLink says this is not a deadline" if item["is_deadline"] is False else "see StudyLink's wording"
            print(f"Apply by {label(item['apply_by'])}: {what}")
            print("\n".join("  " + line for line in item["wording"]))
            print(f"  {item['notice']}, published {item['published']}: {item['source_url']}")
        for item in meta["when_to_apply"]:
            print(f"When to apply for a {item['product']} ({item['source_url']}, page last changed {item['page_modified']})")
            print("\n".join("  " + line for line in item["wording"]))
    else:
        for item in results:
            show_notice(item)


def show_notice(item: dict) -> None:
    print(f"\n{item['title']}\n  published {item['published']}, page last changed {item['page_modified']}: {item['source_url']}")
    for line in item["about"]:
        print(f"  {line}")
    print("Payments")
    for row in item["payment_dates"]:
        paid = "No change" if row["changed"] is False else f"paid {label(row['paid_on'])}"
        print(f"  Normal pay day {label(row['normal_pay_day'])}: {paid}")
    for line in item["payment_notes"]:
        print(f"  {line}")
    print("Declaring income")
    for row in item["declare_income"]:
        who = f"Applies to {row['applies_to']}: " if row["applies_to"] else ""
        print(f"  {who}{row['printed']} ({row['declare_before'] or 'year not worked out'})"
              + (" PASSED" if row["passed"] else ""))
    for line in item["declare_notes"]:
        print(f"  {line}")
    print("Offices and contact centres closed")
    for row in item["closed"]:
        print(f"  {label(row)}: {row['wording']}")
    for section in item["other"]:
        print("\n".join([section["section"], *("  " + line for line in section["text"])]))
    for line in item["notes"]:
        print(f"Note: {line}")
    for line in item["not_read"]:
        print(f"NOT READ: {line}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="StudyLink application and holiday dates (New Zealand)", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("apply-date", help="StudyLink's apply by date and what it means", allow_abbrev=False)
    two = sub.add_parser("holidays", help="holiday pay dates, income deadlines and closures", allow_abbrev=False)
    two.add_argument("holiday", nargs="?", choices=[h for h in HOLIDAYS if h != "other"],
                     help="the newest notice for this holiday; leave out for the notices on the current news page")
    two.add_argument("--year", type=int, help="the news archive of this year")
    three = sub.add_parser("usual", help="the usual weekly day for declaring income", allow_abbrev=False)
    four = sub.add_parser("notices", help="list StudyLink news notices", allow_abbrev=False)
    four.add_argument("--year", type=int, help="the news archive of this year instead of the current news page")
    five = sub.add_parser("read", help="the full wording of one notice", allow_abbrev=False)
    five.add_argument("notice", help="its address, or the last part such as 2026/summer-season-queries")
    for command, action in ((one, apply_date), (two, holidays), (three, usual), (four, notices), (five, read)):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(action=action)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser(), lambda args: args.action(args), show, SOURCE_URL)


if __name__ == "__main__":
    sys.exit(main())
