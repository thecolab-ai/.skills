#!/usr/bin/env python3
"""Read the performance measures in the Department of Internal Affairs' annual report, with their notes."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

import common
from common import InputError, Parser, SourceError, Unsupported, inner, matches, plain, words

INDEX = "https://www.dia.govt.nz/Resource-material-Corporate-Publications-Annual-Reports"
PUBLISHER = "Department of Internal Affairs"
LICENCE = "CC BY 4.0 unless otherwise stated"
SOURCE = common.Source(INDEX, ("www.dia.govt.nz",))
MARKS = {"met": True, "not-met": False, "unmarked": None}
# Headings inside a category, not names of one.
PARTS = ("scope of", "what we intended", "how we performed", "output statement", "overarching purpose")


def report_pages(page) -> dict[str, str]:
    """Year such as "2025/26" and the address of that report's contents page."""
    found = {}
    for anchor in page.find("a"):
        url = urljoin(INDEX, anchor.get("href").strip())
        named = re.search(r"[/-]Annual-Report-(\d{4})-(\d{2}|\d{4})(?:\?OpenDocument)?$", url)
        if named and urlsplit(url).netloc == "www.dia.govt.nz" and int(named[2][-2:]) == (int(named[1]) + 1) % 100:
            found.setdefault(f"{named[1]}/{named[2][-2:]}", url)
    if not found:
        raise SourceError("no annual report pages were found in DIA's list")
    return found


def section(page, base: str) -> str | None:
    """The part of the report with the results of each appropriation."""
    for anchor in page.find("a"):
        if re.search(r"assessment of operations|non financial results", plain(words(anchor))) and "#" not in anchor.get("href"):
            url = urljoin(base, anchor.get("href").strip())
            if urlsplit(url).netloc == "www.dia.govt.nz" and not url.casefold().endswith(".pdf"):
                return url
    return None


def note_numbers(text: str) -> list[int]:
    """The notes a cell points to: "(see Notes 1 and 3)" gives [1, 3]."""
    return [int(number) for group in re.findall(r"\(\s*see Notes?([^)]*)\)", text, re.I) for number in re.findall(r"\d+", group)]


def value(text: str) -> str | None:
    return re.sub(r"\s*\(\s*see Notes?[^)]*\)", "", text, flags=re.I).strip() or None


def report(page) -> dict:
    """Measures, spending and notes of each category, read in page order."""
    ended = re.search(r"For (?:the )?year ended (\d{1,2} \w+ \d{4})", words(page.root))
    measures, spending, groups, skipped = [], [], [], []
    group = note = statement = None
    for node in page.root.walk():
        if node.tag in ("h2", "h3", "h4") and not node.inside("table"):
            note = statement = None
            name = words(node)
            if node.tag == "h4" and name and not plain(name).startswith(PARTS):
                category = re.sub(r"^Category:\s*", "", name)
                top = name if category == name else group["appropriation"] if group else None
                group = {"appropriation": top, "category": None if category == name else category, "summary": None, "notes": {}, "measures": 0}
                groups.append(group)
        elif node.tag == "table" and not (node.parent and node.parent.inside("table")):
            rows = [[words(cell) for cell in cells] for cells in common.table_rows(node)]
            head = next((number for number, row in enumerate(rows) if "performance measure" in [plain(text) for text in row]), None)
            first = plain(rows[0][0]) if rows and rows[0] else ""
            if head is not None and group:
                note = statement = None
                years = [re.fullmatch(r"(actual|standard) (\d{4}/\d\d)", " ".join(text.casefold().split())) for text in rows[head][2:5]]
                if len(rows[head]) != 6 or not all(years) or [year[1] for year in years] != ["actual", "standard", "actual"]:
                    raise SourceError(f"the measures of {group['category'] or group['appropriation']} have other columns than expected")
                if years[1][2] != years[2][2]:
                    raise SourceError("standard and actual are for different years")
                if head:
                    group["summary"] = " ".join(text for row in rows[:head] for text in row if text)
                topic = None
                for row, cells in list(zip(rows, common.table_rows(node)))[head + 1:]:
                    filled = [text for text in row if text]
                    if not filled:
                        continue
                    if len(filled) == 1 and not re.match(r"\d", filled[0]):
                        topic = filled[0]  # a subject line inside the table
                        continue
                    if len(row) != 6 or not re.fullmatch(r"\d+\.\d+", row[0]) or not row[1]:
                        skipped.append({"category": group["category"] or group["appropriation"], "row": " | ".join(filled)[:120],
                                        "reason": "unexpected columns"})
                        continue
                    marks = [image.get("alt") or image.get("title") for image in inner(cells[5], "img")]
                    mark = plain(marks[0]) if marks else ""
                    met = True if re.search(r"has been met|green tick", mark) else False if "not been met" in mark else None
                    group["measures"] += 1
                    measures.append({"id": row[0], "measure": value(row[1]), "topic": topic, "category": group["category"],
                                     "appropriation": group["appropriation"], "year": years[2][2], "actual": value(row[4]),
                                     "standard": value(row[3]), "standard_met": met, "mark": marks[0] if marks else None,
                                     "previous_year": years[0][2], "previous_actual": value(row[2]),
                                     "_notes": note_numbers(" ".join(row)), "_group": group})
            elif group and first.startswith("actual ") and "$" in first:
                if len(rows[0]) != 5 or any(not cell.endswith("$000") for cell in (rows[0][0], *rows[0][2:])):
                    raise SourceError("unexpected spending columns or units")
                note = None
                head = rows[0]
                statement = {"category": group["category"], "appropriation": group["appropriation"], "unit": "$000",
                             "columns": [head[0], *head[2:]], "lines": [], "explanation": []}
                for row in rows[1:]:
                    if len(row) == 5 and any(row):  # a total can lack a name
                        statement["lines"].append({"line": row[1] or None, "values": [row[0] or None, *(text or None for text in row[2:])]})
                    elif any(row):
                        skipped.append({"category": group["category"] or group["appropriation"], "row": " | ".join(row)[:120],
                                        "reason": "a spending row with other columns"})
                spending.append(statement)
            elif note is not None:
                group["notes"][note] += " " + words(node)  # a list the report sets as a table inside a note
        elif group and node.tag in ("p", "li") and not node.inside("table") and not (node.parent and node.parent.inside("p", "li")):
            text = words(node)
            numbered = re.match(r"Note (\d+)\s*[-\u2013:]\s*(.*)", text)
            if numbered:
                note, statement = int(numbered[1]), None
                group["notes"][note] = numbered[2]
            elif note is not None and text:
                group["notes"][note] += " " + text
            elif statement and text:
                statement["explanation"].append(text)
    for item in measures:
        notes = item.pop("_group")["notes"]
        wanted = item.pop("_notes")
        item["notes"] = [{"number": number, "text": notes.get(number)} for number in dict.fromkeys(wanted)]
        for number in wanted:
            if number not in notes:
                skipped.append({"category": item["category"], "row": f"measure {item['id']}", "reason": f"note {number} is not on the page"})
    groups = [item for item in groups if item["measures"]]
    day = common.written_day(ended[1]) if ended else None
    return {"measures": measures, "spending": spending, "groups": groups, "skipped": skipped, "year_ended": day}


def answer(args) -> tuple[list[dict], dict]:
    if args.year and not re.fullmatch(r"\d{4}/\d\d", args.year):
        raise InputError("Write --year as a financial year such as 2025/26")
    query = " ".join(getattr(args, "words", []))
    if getattr(args, "words", None) and not plain(query):
        raise InputError("Give a word to search for")
    reports = report_pages(SOURCE.page(INDEX))
    year = args.year or max(reports)
    if year not in reports:
        raise InputError(f"DIA lists no web page for an annual report of {year}. Choose from: {', '.join(sorted(reports, reverse=True))}")
    part = section(SOURCE.page(reports[year]), reports[year])
    page = SOURCE.page(part) if part else None
    if not page or not any("performance measure" in [plain(words(cell)) for cell in inner(table, "td", "th")] for table in page.find("table")):
        raise Unsupported(f"DIA publishes the {year} result tables only as a PDF, which its robots.txt keeps from automated readers. "
                          f"Open {part or reports[year]} in a browser. Each report also gives the year before it")
    data = report(page)
    if not data["measures"]:
        raise SourceError("no performance measures could be read")
    if any(item["year"] != year for item in data["measures"]) or (
            data["year_ended"] and data["year_ended"].year != int(year[:4]) + 1):
        raise SourceError(f"the results do not match report year {year}")
    names = [item["category"] or item["appropriation"] for item in data["groups"]]
    chosen = common.choose(args.category, names, "Category") if getattr(args, "category", None) else None

    def in_category(item: dict) -> bool:
        return not chosen or chosen == (item["category"] or item["appropriation"])
    if args.command == "categories":
        results = [{"category": item["category"], "appropriation": item["appropriation"], "measures": item["measures"],
                    "summary": item["summary"]} for item in data["groups"]]
    elif args.command == "spending":
        results = [item for item in data["spending"] if in_category(item)]
    else:
        if args.id and not re.fullmatch(r"\d+\.\d+", args.id):
            raise InputError("Write --id as a measure number such as 2.75")
        results = [item for item in data["measures"] if in_category(item) and (not args.id or item["id"] == args.id)
                   and (not args.result or item["standard_met"] is MARKS[args.result])
                   and matches(query, item["measure"], item["topic"], item["category"], item["appropriation"])]
        if args.id and not results and args.id not in [item["id"] for item in data["measures"]]:
            raise InputError(f"The {year} report has no measure {args.id}. Numbers change from year to year")
    ended = data["year_ended"].isoformat() if data["year_ended"] else None
    return results, {"source_url": part, "other_source_urls": [reports[year], INDEX], "latest_data": ended, "report_year": year,
                     "measures_read": len(data["measures"]), "returned": len(results), "partial": bool(data["skipped"]),
                     "skipped_count": len(data["skipped"]), "skipped": data["skipped"]}


def show(results: list[dict], meta: dict) -> None:
    print(f"DIA annual report {meta['report_year']}, year ended {meta.get('latest_data') or 'not stated'}. {meta['returned']} results")
    for item in results:
        name = item["category"] or item["appropriation"]
        if "summary" in item:
            print(f"{'  ' if item['category'] else ''}{name}. Measures: {item['measures']}" + (f". {item['summary']}" if item["summary"] else ""))
        elif "lines" in item:
            print(f"\n{name} ({item['unit']})\n  Columns: {' / '.join(item['columns'])}")
            for line in item["lines"]:
                print(f"  {line['line'] or '(no name given)'}: {' / '.join(part or 'blank' for part in line['values'])}")
            for text in item["explanation"]:
                print(f"  {text}")
        else:
            met = {True: "standard met", False: "standard not met", None: item["mark"] or "no mark published"}[item["standard_met"]]
            print(f"\n{item['id']}  {item['measure']}\n  {name}" + (f", {item['topic']}" if item["topic"] else ""))
            print(f"  {item['year']}: {item['actual'] or 'blank'} (standard {item['standard'] or 'blank'}; {met})"
                  f"\n  {item['previous_year']}: {item['previous_actual'] or 'blank'}")
            for note in item["notes"]:
                print(f"  Note {note['number']}: {note['text'] or 'not on the page'}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("measures", help="results against standards, with the report's notes")
    find.add_argument("words", nargs="*", help="words in the measure or category, such as gambling venues")
    find.add_argument("--id", help="a measure number, such as 2.75")
    find.add_argument("--result", choices=tuple(MARKS), help="only measures the report marks as met or not met, or leaves unmarked")
    spend = sub.add_parser("spending", help="revenue and expenses of each category")
    names = sub.add_parser("categories", help="list the categories and their published totals")
    for command in (find, spend):
        command.add_argument("--category", help="one category, such as 'Charities Regulation'")
    for command in (find, spend, names):
        command.add_argument("--year", help="financial year such as 2025/26. The newest report is the default")
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return common.run(parser, argv, SOURCE, PUBLISHER, LICENCE, answer, show)


if __name__ == "__main__":
    raise SystemExit(main())
