#!/usr/bin/env python3
"""Find OIA responses, proactive releases and briefing titles published by the Department of Internal Affairs."""
from __future__ import annotations

import re
from calendar import monthrange
from datetime import date

import common
from common import InputError, Parser, SourceError, inner, matches, plain, words

ROOT = "https://www.dia.govt.nz/"
OIA = ROOT + "Official-Information-Act-Requests-2"
PROACTIVE = ROOT + "Proactive-Releases"
PUBLISHER = "Department of Internal Affairs"
LICENCE = "CC BY 4.0 unless otherwise stated"
TYPES = ("oia", "release", "briefing")
DEPARTMENT = "Departmental papers"
SOURCE = common.Source(OIA, ("www.dia.govt.nz",))
# Names the page has used for one portfolio over the years.
SAME_PORTFOLIO = {"cvs": "Community and Voluntary Sector", "community voluntary services": "Community and Voluntary Sector"}


def slash_day(text: str) -> date | None:
    """The latest day in a decision date cell, or None when any part of it is not a plausible day."""
    parts = text.split()
    days = []
    for part in parts:
        found = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d\d)", part)
        if not found:
            return None
        year = int(found[3]) + (2000 if len(found[3]) == 2 else 0)
        try:
            day = date(year, int(found[2]), int(found[1]))
        except ValueError:
            return None
        if not date(2010, 1, 1) <= day <= common.today():
            return None
        days.append(day)
    return max(days) if days else None


def oia_responses(page) -> tuple[list[dict], list[dict]]:
    tables = [table for table in page.find("table")
              if [plain(words(cell)) for cell in (common.table_rows(table) or [[]])[0]]
              == ["refno", "oia decision date", "request detail", "link to response"]]
    if len(tables) != 1:
        raise SourceError("the OIA response table was not found")
    records, skipped = [], []
    for number, cells in enumerate(common.table_rows(tables[0])[1:], 1):
        texts = [words(cell) for cell in cells]
        if not any(texts):
            continue  # a spacer row
        if len(cells) != 4 or not texts[0] or not texts[2]:
            skipped.append({"list": "oia", "row": number, "text": " | ".join(texts)[:120], "reason": "missing columns"})
            continue
        day = slash_day(texts[1])
        files = common.links(cells[3], ROOT)
        record = {"type": "oia", "title": texts[2], "reference": texts[0].replace("\u2013", "-"),
                  "date": day.isoformat() if day else None, "date_published_as": texts[1],
                  "portfolio": None, "files": files}
        notes = []
        if day is None:
            notes.append("The decision date is printed in a form that is not a plausible day, so date filters leave it out")
        if not files:
            notes.append("The page prints no working link for this response: " + texts[3])
        if notes:
            record["note"] = ". ".join(notes)
        records.append(record)
    if not records:
        raise SourceError("the OIA response table has no readable rows")
    return records, skipped


def period(text: str) -> tuple[date | None, date | None]:
    """First and last day of "1 April to 30 April 2024" or "March 2026 - 30 April 2026"; None where unclear."""
    ends = re.findall(r"(?:(\d{1,2})\s+)?([A-Za-z]{3,10})(?:\s+(\d{4}))?(?=\s*(?:to\b|-|\u2013|$))", text)
    found = []
    for day, name, year in ends[-2:]:
        month = common.month_number(name)
        if not month:
            return None, None
        found.append([int(day) if day else None, month, int(year) if year else None])
    if not found or found[-1][2] is None:
        return None, None
    if found[0][2] is None:
        found[0][2] = found[-1][2]
    first, last = found[0], found[-1]
    try:
        start = date(first[2], first[1], first[0] or 1)
        end = date(last[2], last[1], last[0] or monthrange(last[2], last[1])[1])
    except ValueError:
        return None, None
    return (start, end) if start <= end else (None, None)


def release_day(text: str) -> tuple[date | None, date | None, str | None]:
    """Earliest day, latest day and the date as precisely as it is written."""
    day = common.written_day(text)
    if day:
        return day, day, day.isoformat()
    start, end = period(text) if re.fullmatch(r"[A-Za-z]+ \d{4}", text) else (None, None)
    return start, end, start.strftime("%Y-%m") if start else None


def proactive(page) -> tuple[list[dict], list[dict], list[str]]:
    """Releases and briefing titles in page order, read heading by heading."""
    records, skipped, portfolios = [], [], []
    area = heading = group = None
    for node in page.root.walk():
        if node.tag in ("h1", "h2"):
            name = plain(words(node))
            area = {"departmental papers": "dep", "ministers papers": "min"}.get(name) or (
                "brief" if name.startswith("proactive release of briefing titles") else None)
            heading = group = None
        elif node.tag == "h3" and words(node):
            heading = words(node)
            named = re.match(r"Ministers.? papers\s*[-\u2013]\s*(.+)", heading) if area == "min" else None
            group = named[1] if named else None
        elif node.tag == "table" and area and not (node.parent and node.parent.inside("table")):
            rows = common.table_rows(node)
            top = [words(cell) for cell in rows[0]] if rows else []
            if area == "brief":
                label = re.sub(r"(?i)^briefing titles:?\s*", "", top[0]) if top else ""
                label = re.sub(r"\s+\d{1,2}\s*(?:[-\u2013]|[A-Z]).*\d{4}$", "", label).strip()
                portfolio = SAME_PORTFOLIO.get(plain(label), label) or None
                dates = re.sub(r"^.*?titles:\s*", "", heading or "", flags=re.I)
                start, end = period(dates)
                for cells in rows[1:]:
                    title = " ".join(words(cell) for cell in cells).strip()
                    if title:
                        records.append({"type": "briefing", "title": title, "reference": None,
                                        "date": None, "date_published_as": dates,
                                        "period_start": start.isoformat() if start else None,
                                        "period_end": end.isoformat() if end else None,
                                        "portfolio": portfolio, "files": []})
                portfolios.append(portfolio)
                continue
            if [plain(text) for text in top] != ["date", "title"]:
                skipped.append({"list": "release", "section": heading, "reason": "a table without Date and Title columns"})
                continue
            portfolio = DEPARTMENT if area == "dep" else group
            portfolios.append(portfolio)
            for number, cells in enumerate(rows[1:], 1):
                texts = [words(cell) for cell in cells]
                if not any(texts):
                    continue
                if len(cells) != 2 or not texts[1]:
                    skipped.append({"list": "release", "section": heading, "row": number,
                                    "text": " | ".join(texts)[:120], "reason": "missing columns"})
                    continue
                start, end, written = release_day(texts[0])
                records.append({"type": "release", "title": texts[1], "reference": None, "date": written,
                                "date_published_as": texts[0], "period_start": start.isoformat() if start else None,
                                "period_end": end.isoformat() if end else None, "portfolio": portfolio,
                                "section": heading, "files": common.links(cells[1], ROOT)})
        elif node.tag == "li" and area == "min" and heading and not node.inside("table"):
            files = common.links(node, ROOT)
            if files:  # a release given as a list below its own heading
                portfolios.append(group)
                records.append({"type": "release", "title": words(node), "reference": None, "date": None,
                                "date_published_as": None, "period_start": None, "period_end": None,
                                "portfolio": group, "section": heading, "files": files})
    found = {record["type"] for record in records}
    if found != {"release", "briefing"}:
        raise SourceError("the proactive release page no longer has both release tables and briefing titles")
    return records, skipped, [name for name in dict.fromkeys(portfolios) if name]


def span(record: dict) -> tuple[str, str] | None:
    if record["type"] == "oia":
        return (record["date"], record["date"]) if record["date"] else None
    return (record["period_start"], record["period_end"]) if record["period_start"] else None


def answer(args) -> tuple[list[dict], dict]:
    if args.command == "ref":
        wanted = re.sub(r"\W+", "", args.reference)
        if not re.fullmatch(r"\d{5,}", wanted):
            raise InputError("Give a DIA OIA reference such as 2526-0568")
    if args.command == "search" and not plain(" ".join(args.words)):
        raise InputError("Give at least one word to search for")
    types = ("oia",) if args.command == "ref" else (args.type,) if args.type else TYPES
    portfolio = getattr(args, "portfolio", None)
    if portfolio and types == ("oia",):
        raise InputError("DIA does not give a portfolio for OIA responses. Leave out --portfolio, or ask for releases or briefings")
    if portfolio:
        types = tuple(kind for kind in types if kind != "oia")
    start = getattr(args, "since", None)
    end = getattr(args, "until", None)
    if start and end and start > end:
        raise InputError("--from is after --to")

    records, skipped, urls = [], [], []
    if "oia" in types:
        page = SOURCE.page(OIA)
        found, missed = oia_responses(page)
        records += found
        skipped += missed
        urls.append(OIA)
    if set(types) - {"oia"}:
        found, missed, portfolios = proactive(SOURCE.page(PROACTIVE))
        if portfolio:
            portfolio = common.choose(portfolio, portfolios, "Portfolio")
            found = [record for record in found if record["portfolio"] == portfolio]
        records += [record for record in found if record["type"] in types]
        skipped += [item for item in missed if item["list"] in types]
        urls.append(PROACTIVE)

    read_total = len(records)
    newest = max((span(record)[1] for record in records if span(record)), default=None)
    if args.command == "ref":
        def has_reference(text):
            parts = re.findall(r"(?<!\d)\d{2}/?\d{2}\s*[-– ]?\s*\d{3,4}(?!\d)", text)
            return any(re.sub(r"\D", "", part) == wanted for part in parts)

        records = [record for record in records if has_reference(record["reference"])
                   or any(has_reference(file["label"]) for file in record["files"])]
    elif args.command == "search":
        query = " ".join(args.words)
        records = [record for record in records
                   if matches(query, record["title"], record.get("section"), record["reference"],
                              *(file["label"] for file in record["files"]))]
    undated = 0
    if start or end:
        undated = sum(span(record) is None for record in records)
        records = [record for record in records if span(record)
                   and (not start or span(record)[1] >= start.isoformat())
                   and (not end or span(record)[0] <= end.isoformat())]
    records.sort(key=lambda record: (span(record) or ("", ""))[1], reverse=True)
    limit = getattr(args, "limit", None) or len(records)
    details = {"source_url": urls[0], "other_source_urls": urls[1:], "latest_data": newest,
               "searched": list(types), "records_read": read_total, "matches": len(records),
               "returned": min(limit, len(records)), "more_available": len(records) > limit,
               "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}
    if portfolio:
        details["portfolio"] = portfolio
    if undated:
        details["undated_matches_left_out"] = undated
    return records[:limit], details


def show(results: list[dict], meta: dict) -> None:
    print(f"{meta['returned']} of {meta['matches']} matches from {meta['records_read']} published entries "
          f"({', '.join(meta['searched'])}), newest first")
    if meta.get("undated_matches_left_out"):
        print(f"{meta['undated_matches_left_out']} more match but have no usable date")
    for record in results:
        day = record["date"] or record["date_published_as"] or "no date given"
        name = {"oia": "OIA response", "release": "Proactive release", "briefing": "Briefing title"}[record["type"]]
        extra = record["reference"] or record["portfolio"] or ""
        print(f"\n{day}  {name}  {extra}\n  {record['title']}")
        for file in record["files"]:
            print(f"  {file['label']}: {file['url']}")
        if record["type"] == "briefing":
            print("  Title only. DIA gives no document here")
        if record.get("note"):
            print(f"  Note: {record['note']}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="find releases whose title has all of these words")
    search.add_argument("words", nargs="+")
    latest = sub.add_parser("latest", help="list the newest releases")
    for command in (search, latest):
        command.add_argument("--type", choices=TYPES, help="only OIA responses, proactive releases or briefing titles")
        command.add_argument("--portfolio", help="minister's portfolio of releases and briefings, or 'Departmental papers'")
        command.add_argument("--from", dest="since", type=common.iso_day, metavar="YYYY-MM-DD")
        command.add_argument("--to", dest="until", type=common.iso_day, metavar="YYYY-MM-DD")
        command.add_argument("--limit", type=common.count, default=20)
    ref = sub.add_parser("ref", help="look up one OIA reference")
    ref.add_argument("reference", metavar="REFERENCE", help="for example 2526-0568")
    for command in (search, latest, ref):
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return common.run(parser, argv, SOURCE, PUBLISHER, LICENCE, answer, show)


if __name__ == "__main__":
    raise SystemExit(main())
