#!/usr/bin/env python3
"""Commerce Commission merger and trade practice decisions: how many, with what outcome, and how long they took."""
from __future__ import annotations

import re
from html import unescape
from typing import Any, Iterable
from urllib.parse import urljoin

from frame import Answer, Fail, Parser, get, run

from pdf_text import PdfError, read_pdf
from tables import MARKS, LayoutError, read_table

PAGE = "https://www.comcom.govt.nz/about-us/strategic-planning-and-accountability-reporting/mergers-and-trade-practices-statistics/"
HOSTS = ("www.comcom.govt.nz",)
SOURCE = (PAGE, "Commerce Commission", "CC BY 4.0")
FILE = re.compile(r'<a\s[^>]*?href="([^"]*/assets/[^"]+\.pdf)"[^>]*>(.*?)</a>', re.I | re.S)
TABLES = {"mergers": "mergers determinations", "trade-practices": "trade practices determinations"}
SECTIONS = {"mergers": {"clearances": "section 66", "authorisations": "section 67", "investigations": "section 47"},
            "trade-practices": {"authorisations": "section 58", "collaborative": "section 65A"}}


def load(table: str) -> tuple[dict, Any]:
    page = get(PAGE, HOSTS)
    url = next((urljoin(PAGE, unescape(href)) for href, inner in FILE.findall(page.text)
                if TABLES[table] in " ".join(unescape(re.sub(r"<[^>]+>", " ", inner)).casefold().split())), None)
    if not url:
        raise Fail(6, "the statistics page no longer links this table: its layout has changed")
    reply = get(url, HOSTS, timeout=40)
    if reply.body.lstrip()[:5] != b"%PDF-":
        raise Fail(6, f"the source did not send a PDF: {url}")
    try:
        pages = read_pdf(reply.body)
        if len(pages) != 1:
            raise LayoutError("expected a single-page table")
        found = read_table(pages[0]["rows"])
        if set(found["sections"]) != set(SECTIONS[table].values()):
            raise LayoutError("unexpected section headings, cannot assign figures to sections")
        if pages[0].get("unreadable"):
            found["problems"].append(pages[0]["unreadable"])
    except (PdfError, LayoutError) as exc:
        raise Fail(6, f"the table cannot be read ({exc}): open {url}") from exc
    if not found["records"]:
        raise Fail(6, f"no figures were found in the table: open {url}")
    return found, reply


def wanted(columns: list[dict], year: str) -> set[str]:
    """Period ends for --year. A half year is never mixed into the full year of the same name."""
    if year == "all":
        return {c["period_end"] for c in columns}
    full = [c for c in columns if c["period_end"].endswith("06-30")]
    if year == "latest":
        return {c["period_end"] for c in columns if c["period_end"] >= full[-1]["period_end"]}
    match = re.fullmatch(r"(?:20)?(\d\d)/(?:20)?(\d\d)(?:[ -]?(hy))?", year.strip(), re.I)
    if match:
        name = f"20{match[1]}/{match[2]}"
        chosen = {c["period_end"] for c in columns if c["financial_year"] == name and (not match[3] or c["period_end"].endswith("12-31"))}
        if chosen:
            return chosen
    raise Fail(2, f"no period '{year}': use latest, all, or a financial year from {columns[0]['financial_year']} to {columns[-1]['financial_year']}, such as 2024/25")


def answer(args: Any) -> Answer:
    found, reply = load(args.command)
    ends = wanted(found["columns"], args.year)
    act = SECTIONS[args.command].get(args.section)
    records = [r for r in found["records"] if not act or r["act_section"] == act]
    if not records:
        raise Fail(6, f"the {args.section} part of the table was not found: open {reply.url}")
    marks = set()
    for record in records:
        record["table"] = args.command
        record["values"] = [v for v in record["values"] if v["period_end"] in ends]
        marks |= set(record.pop("note_marks")) | {m for v in record["values"] for m in v.pop("note_marks", "")}
    last = found["columns"][-1]
    notes = ["Financial years run from 1 July to 30 June. 2024/25 ended on 30 June 2025."]
    if any(v["period"].startswith("half") for v in records[0]["values"]):
        notes.append(f"{last['financial_year']} HY is read as the half year to {last['period_end']} (HY in the source). Do not compare it with a full year.")
    notes.append("total_all_years covers every period in the table, including the half year. For working days it is the Commission's average over all the years.")
    notes.append("Total applications decided includes withdrawals. Investigations and statements issued have separate counts. Working days are averages and can rest on one or two cases.")
    if any(v["value"] is None for r in records for v in r["values"]):
        notes.append("value null: published says why, N/A, a process that did not exist yet, or a blank cell. It is not zero.")
    notes += [f"{mark} {found['notes'][mark]}" for mark in sorted(marks, key=MARKS.index) if mark in found["notes"]]
    return Answer(records, {"source_url": reply.url, "retrieved_at": reply.retrieved_at, "latest_data": last["period_end"],
                            "periods_available": [c["financial_year"] + (" HY" if c["period"].startswith("half") else "") for c in found["columns"]],
                            "partial": bool(found["problems"]), "skipped": len(found["problems"]), "skipped_reasons": found["problems"], "notes": notes})


def show(result: Answer) -> Iterable[str]:
    section = None
    for row in result.results:
        if row["section"] != section:
            section = row["section"]
            yield f"{section} ({row['act_section']} of the Commerce Act)"
        values = "; ".join(f"{v['financial_year']}{' HY' if v['period'].startswith('half') else ''} {v['published'] if v['value'] is None else v['value']}"
                           + (" (nothing decided)" if v.get("remark") else "") for v in row["values"])
        yield f"  {row['measure']}{' (average)' if row['unit'] != 'number' and not row['measure'].startswith('Average') else ''}: {values}"


def build_parser() -> Parser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, words in (("mergers", "merger clearances, authorisations and investigations"),
                        ("trade-practices", "restrictive trade practice authorisations and collaborative activities")):
        command = commands.add_parser(name, help=words)
        command.add_argument("--section", choices=[*SECTIONS[name], "all"], default="all")
        command.add_argument("--year", default="latest", help="latest (the last full year and any half year since), all, or a year such as 2024/25")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build_parser(), answer, show, SOURCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
