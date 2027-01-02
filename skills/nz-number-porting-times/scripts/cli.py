#!/usr/bin/env python3
"""Time limits and rules for moving a New Zealand phone number, from the Commerce Commission's number portability terms."""
from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any

import support
from grid import tables
from pdftext import Pdf
from support import ArgumentParser, SkillError, changed, fold, positive, run

PAGE = ("https://www.comcom.govt.nz/regulated-industries/telecommunications/regulated-services/copper-services/"
        "local-and-mobile-number-portability/")
NAME = "nz-number-porting-times"
MONTHS = {name: i for i, name in enumerate(calendar.month_name) if name}
DAY = r"(\d{1,2}) (" + "|".join(MONTHS) + r") (20\d\d)"
TYPES = {"simple-mobile": "simple_mobile", "complex-mobile": "complex_mobile", "simple-landline": "simple_landline", "complex-landline": "complex_landline"}
STAGES = {"request": "Port Request", "activation": "Port Activation", "change": "Approved Port Change", "relinquishment": "Ported Number Relinquishment", "expiry": "Port Expiry", "withdrawal": "Port Withdrawal"}
PARTIES = {"LSP": "old provider (Losing Service Provider)", "GSP": "new provider (Gaining Service Provider)", "Losing Carrier": "old network (Losing Carrier)",
           "Other Carrier and Donor Carrier": "other networks and the number's first network (Other Carrier and Donor Carrier)", "Responding Party (GSP or LSP)": "whichever provider is asked (GSP or LSP)",
           "Gaining Carrier and Losing Carrier": "both networks (Gaining Carrier and Losing Carrier)", "Host Carrier": "the network the number is on (Host Carrier)"}
BROKEN = {"Approves/Reje cts": "Approves/Rejects", "Relinquishmen t": "Relinquishment", "Relinquish ment": "Relinquishment", "Respondi ng": "Responding"}  # words the PDF splits at a cell's edge
SHORT = "LSP old provider, GSP new provider, LC old network, GC new network, RFS Date agreed switch date and time window, APC change to an approved port; PR, PA, APC, NR, PE and PW with a number are steps"
COUNTS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
NOTE = ("Working hours and minutes count only 8.00am to 6.00pm on Business Days, which include Saturdays (see 'rules \"business day\"'). Each limit is for one step: do not add steps together or work out a finishing time from them. "
        "Landline means Local Number in the terms.")


def iso(match: re.Match[str]) -> str:
    return date(int(match[3]), MONTHS[match[2]], int(match[1])).isoformat()


def documents() -> tuple[str, str, str, list[dict[str, str]]]:
    """(newest terms, its determination, their date, every document) from the Commission's page."""
    page_html = support.fetch_page(PAGE, "Number-Portability")
    listed = []
    for url in support.links(page_html, PAGE, r"\.pdf$"):
        name = url.rsplit("/", 1)[1].replace("-", " ")
        when = re.search(DAY, name)
        listed.append({"file": name.removesuffix(".pdf"), "date": iso(when) if when else None, "url": url})
    terms = sorted((d for d in listed if d["date"] and "Attachment B" in d["file"] and "Portability" in d["file"]), key=lambda d: d["date"])
    if not terms:
        raise changed("the Commission's page no longer lists the number portability terms (Attachment B)")
    same = [d for d in listed if d["date"] == terms[-1]["date"] and "NZCC" in d["file"]]
    if len(same) != 1:
        raise changed(f"expected one determination dated {terms[-1]['date']} on the Commission's page, found {len(same)}")
    return terms[-1]["url"], same[0]["url"], terms[-1]["date"], listed


def read_pdf(url: str) -> tuple[list[tuple[list, list]], str]:
    body, retrieved = support.fetch_file(url, NAME)
    if not body.startswith(b"%PDF"):
        raise changed(f"{url} is not a PDF")
    pdf = Pdf(lambda start, size: body[start:start + size], body[-4096:])
    return [pdf.layout(i) for i in range(pdf.count)], retrieved


def words(pages: list[tuple[list, list]]) -> str:
    return " ".join(" ".join(line["text"] for lines, _ in pages for line in lines).split())


def decision(url: str, issued: str) -> tuple[dict[str, Any], str]:
    """Number and dates, from the determination's own text. Its file name has had the wrong number."""
    pages, retrieved = read_pdf(url)
    text = words(pages)
    number = re.search(r"\[(20\d\d)\] NZCC (\d+)", words(pages[:1]))
    start = re.search(r"commencement date shall be " + DAY, text)
    ends = {kind: re.search(rf"relates to {kind} Number Portability, will expire on the (?:\d )?earlier of:\s?\d* \d+\.1 " + DAY, text) for kind in ("Local", "Cellular")}
    if not number or not start or not all(ends.values()):
        raise changed("the determination's number, start date or expiry dates could not be read")
    return {"decision": number[0], "issued": issued, "in_force_from": iso(start), "expires_landline": iso(ends["Local"]), "expires_mobile": iso(ends["Cellular"]),
            "expiry_note": "or earlier, if the service stops being a designated service under the Telecommunications Act", "determination_url": url}, retrieved


def open_terms() -> tuple[list[tuple[list, list]], dict[str, Any], list[str]]:
    terms, determination, issued, listed = documents()
    facts, _ = decision(determination, issued)
    pages, retrieved = read_pdf(terms)
    cover = words(pages[:1])
    if "Number Portability" not in cover or facts["decision"] not in cover:
        raise changed(f"the terms on the Commission's page do not belong to decision {facts['decision']}")
    warnings, today = [], support.today().isoformat()
    if today < facts["in_force_from"]:
        warnings.append(f"NOT YET IN FORCE: these terms start on {facts['in_force_from']}. The earlier determination is on the source page.")
    if today > min(facts["expires_landline"], facts["expires_mobile"]):
        warnings.append(f"STALE: this determination expired on {min(facts['expires_landline'], facts['expires_mobile'])} and no newer terms are on the Commission's page.")
    if newer := [d["file"] for d in listed if (d["date"] or "") > issued]:
        warnings.append(f"The Commission's page has a newer document that may change these terms: {'; '.join(newer)}.")
    return pages, {"source_url": terms, "source_page": PAGE, "retrieved_at": retrieved, "latest_data": issued, **facts}, warnings


def mend(text: str) -> str:
    for broken, whole in BROKEN.items():
        text = text.replace(broken, whole)
    return text


def service_levels(pages: list[tuple[list, list]], skipped: list[str]) -> list[dict[str, Any]]:
    """Table 2 of the appendix: the limit for each party and step."""
    out: list[dict[str, Any]] = []
    started = False
    for number, (lines, rules) in enumerate(pages, 1):
        started = started or any(re.match(r"Table 2: Service Levels", line["text"]) for line in lines)
        if not started:
            continue
        grids = [t for t in tables(lines, rules) if t["rows"][0][:3] == ["Party", "Process", "Action"]]
        if not grids:
            if out:
                break
            continue
        heads, *rows = grids[0]["rows"]
        kinds = [f"{top} {below}".strip() for top, below in zip(heads[3:], rows[0][3:])]
        if [re.sub(r"(?<=\w) (Pre-|Post-).*", "", kind) for kind in kinds] != ["Local Simple", "Complex", "Mobile Simple", "Complex"]:
            raise changed(f"the columns of the service level table on page {number} are now {kinds}")
        for party, process, action, *limits in rows[1:]:
            if not party and not process and out:  # the last row of the page before runs on
                last = out[-1]
                for i, extra in enumerate((action, *limits)):
                    last["cells"][i] = f"{last['cells'][i]} {extra}".strip()
                continue
            out.append({"party": mend(party), "process": mend(process), "cells": [action, *limits], "page": number})
    rows = []
    for row in out:
        action, *limits = (mend(cell) for cell in row["cells"])
        if row["process"] not in STAGES.values() or not action or not all(re.search(r"\b(Hours?|Minutes|Days)\b", limit) for limit in limits):
            skipped.append(f"page {row['page']}: {row['party']} {action}".strip())
            continue
        rows.append({"stage": row["process"], "who": PARTIES.get(row["party"], row["party"]), "action": action, "simple_mobile": limits[2], "complex_mobile": limits[3], "simple_landline": limits[0],
                     "complex_landline": limits[1], "table": "Appendix Table 2", "page": row["page"]})
    return rows


def process_tables(pages: list[tuple[list, list]], skipped: list[str]) -> list[dict[str, Any]]:
    """The timing tables beside the port request, activation and change processes."""
    rows: list[dict[str, Any]] = []
    stage = ""
    for number, (lines, rules) in enumerate(pages, 1):
        heading = next((m[1] for line in lines if (m := re.match(r"(.+) Process Timing Table$", line["text"]))), None)
        grids = [t for t in tables(lines, rules) if t["rows"][0][0] == "Flowchart"]
        if heading:
            stage = heading
        if not grids:
            stage = "" if not heading else stage
            continue
        if not stage:
            raise changed(f"the timing table on page {number} has no heading")
        head, *body = grids[0]["rows"]
        same_for_all = len(head) == 3 and fold(head[2]) in ("all relinquishments", "response times")
        kinds = head[2:] if same_for_all else body.pop(0)[2:]
        if not same_for_all and [fold(kind) for kind in kinds] not in (["simple local port", "complex local mobile port", "simple mobile port"], ["simple local port", "complex local and mobile port", "simple mobile port"]):
            skipped.append(f"page {number}: the {stage} table, whose columns are now {kinds}")
            continue
        for steps, action, *limits in body:
            limits = limits * 3 if same_for_all else limits
            if not steps and not action:  # a heading inside the table
                continue
            if same_for_all and re.fullmatch(r"Entire .+ Process", steps) and not action:
                action = steps
            if not re.match(r"[A-Z]{2,3}\d|Entire ", steps) or not action or not all(re.search(r"\b(hours?|minutes|days)\b", limit, re.I) for limit in limits):
                skipped.append(f"page {number}: {steps} {action}".strip())
                continue
            simple, complex_, mobile = limits
            rows.append({"stage": stage, "steps": steps, "action": action, "simple_mobile": mobile, "complex_mobile": complex_, "simple_landline": simple, "complex_landline": complex_,
                         "table": f"{stage} Process Timing Table", "page": number})
    return rows


def minutes(text: str) -> int | None:
    """The size of a single working-time limit, to compare two of them."""
    match = re.search(r"\b(\d+|" + "|".join(COUNTS) + r") Working (Minutes|Hours?)\b", text)
    return (int(match[1]) if match[1].isdigit() else COUNTS.index(match[1]) + 1) * (1 if match[2] == "Minutes" else 60) if match else None


def disagreements(main: list[dict[str, Any]], levels: list[dict[str, Any]], types: list[str]) -> list[str]:
    """Port types for which the timing table and the service level table give a party different times for the switch."""
    out = []
    whole = next((r for r in main if r["stage"] == STAGES["activation"] and "GSP actions" in r["simple_mobile"]), None)
    for party, words_ in (("GSP", r"(\w+ Working \w+) for GSP actions"), ("Losing Carrier", r"(\w+ Working \w+) for LC action")):
        level = next((r for r in levels if r["stage"] == STAGES["activation"] and r["who"] == PARTIES[party]), None)
        for shown in types:
            field = TYPES[shown]
            part = re.search(words_, whole[field]) if whole else None
            if part and level and minutes(part[1]) != minutes(level[field]):
                out.append(f"The terms disagree on the {PARTIES[party].split(' (')[0]}'s time for the switch of a {shown.replace('-', ' ')} number: {part[1]} on page {whole['page']} ('times'), "
                           f"{level[field].removeprefix('Within ')} on page {level['page']} ('steps'). Quote both.")
    return out


def limits(args: Any, reader: Any, needed: int) -> tuple[list[dict[str, Any]], dict[str, Any], tuple[str, ...]]:
    skipped: list[str] = []
    pages, extra, warnings = open_terms()
    rows = reader(pages, skipped)
    if len(rows) < needed:
        raise changed(f"expected at least {needed} time limits in the terms, read {len(rows)}")
    for stage in STAGES.values():
        if not any(r["stage"] == stage for r in rows):
            skipped.append(f"missing stage: {stage}")
    if args.stage in (None, "activation"):
        warnings += disagreements(process_tables(pages, []), service_levels(pages, []), [args.type] if args.type else list(TYPES))
    if args.stage:
        rows = [r for r in rows if r["stage"] == STAGES[args.stage]]
        if not rows:
            raise changed(f"could not read the {args.stage} stage in this table")
    shown = [TYPES[args.type]] if args.type else list(TYPES.values())
    rows = [{k: v for k, v in r.items() if k in shown or k not in TYPES.values()} for r in rows]
    extra.update(support.page(rows, args.limit)[1], abbreviations=SHORT, note=NOTE)
    who = ("who",) if rows and "who" in rows[0] else ()
    return support.page(rows, args.limit)[0], support.finish(extra, warnings, skipped), ("stage", *who, "action", *shown)


def cmd_times(args):
    return limits(args, process_tables, 6)


def cmd_steps(args):
    return limits(args, service_levels, 11)


def rule_text(pages: list[tuple[list, list]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Numbered paragraphs and defined terms, and the paragraph numbers that seem to be missing."""
    out: list[dict[str, Any]] = []
    gaps: list[str] = []
    heading, current, last = "", None, 0
    for number, (lines, rules) in enumerate(pages, 1):
        for table in tables(lines, rules):
            if table["rows"][0] != ["Term", "Definition"]:
                continue
            for term, text in table["rows"][1:]:
                if term:
                    out.append({"kind": "definition", "number": None, "title": term, "text": text, "page": number})
                elif out and out[-1]["kind"] == "definition":
                    out[-1]["text"] += f" {text}"
        ruled = tables(lines, rules)
        for line in lines:
            text = line["text"]
            if line["size"] < 11 or any(t["top"] < line["y"] <= t["bottom"] for t in ruled):
                continue
            start = re.match(r"(\d{1,3})\.(?: |$)", text)
            if start and line["x0"] < 80 and int(start[1]) > last:
                if int(start[1]) != last + 1:
                    gaps.append(f"{last + 1} to {int(start[1]) - 1}")
                last = int(start[1])
                current = {"kind": "paragraph", "number": last, "title": heading, "text": text[start.end():], "page": number}
                out.append(current)
            elif line["x0"] < 80:
                if last:
                    heading = text
                current = None
            elif current is not None:
                current["text"] = f"{current['text']} {text}".strip()
    return out, gaps


def cmd_rules(args):
    if (args.query is None) == (args.paragraph is None):
        raise SkillError(2, "give words to look for, or --paragraph NUMBER")
    if args.query is not None and not fold(args.query):
        raise SkillError(2, "the words to look for must not be empty")
    pages, extra, warnings = open_terms()
    rows, gaps = rule_text(pages)
    if len(rows) < 60 or not any(r["kind"] == "definition" for r in rows):
        raise changed(f"only {len(rows)} rules and definitions could be read from the terms")
    if gaps:
        warnings.append(f"PARTIAL: paragraph(s) {', '.join(gaps)} could not be read.")
    if args.paragraph is not None:
        last = max((r["number"] or 0 for r in rows), default=0)
        rows = [r for r in rows if r["number"] == args.paragraph]
        if not rows and args.paragraph <= last:
            raise changed(f"paragraph {args.paragraph} could not be read from the terms")
        if not rows:
            raise SkillError(2, f"there is no paragraph {args.paragraph} in the terms")
    else:
        wanted = set(fold(args.query).split())
        plural = {w: {w, f"{w}s", w.removesuffix("s"), w.removesuffix("ies") + "y" if w.endswith("ies") else w} for w in wanted}
        rows = [r for r in rows if (have := set(fold(f"{r['title']} {r['text']}").split())) and all(forms & have for forms in plural.values())]
        exact = fold(args.query)
        rows.sort(key=lambda r: (fold(r["title"]) != exact, r["kind"] != "definition" or not all(forms & set(fold(r["title"]).split()) for forms in plural.values()), r["page"]))
    shown, counts = support.page(rows, args.limit)
    if gaps:
        counts["complete"] = False
    extra.update(counts, note="Text as published. Numbers in the text are paragraph numbers of the same terms. This is not legal advice.")
    return shown, support.finish(extra, warnings), ("kind", "number", "title", "text", "page")


def cmd_decision(args):
    terms, determination, issued, listed = documents()
    facts, retrieved = decision(determination, issued)
    today = support.today().isoformat()
    row = {**facts, "in_force_today": facts["in_force_from"] <= today <= min(facts["expires_landline"], facts["expires_mobile"]), "terms_url": terms,
           "documents": [d for d in listed if d["date"] == issued], "earlier_documents": len([d for d in listed if (d["date"] or "") < issued])}
    warnings = [f"The Commission's page has a newer document that may change this decision: {d['file']}." for d in listed if (d["date"] or "") > issued]
    if not row["in_force_today"]:
        warnings.append("This determination is not in force today.")
    return [row], support.finish({"source_url": determination, "source_page": PAGE, "retrieved_at": retrieved, "latest_data": issued, "total": 1, "returned": 1, "complete": True}, warnings), (
        "decision", "issued", "in_force_from", "expires_landline", "expires_mobile", "in_force_today", "terms_url")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, func, summary in (("times", cmd_times, "the main time limits: notice, the old provider's answer, the switch, changes"), ("steps", cmd_steps, "every service level, by who must act")):
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        command.add_argument("--type", choices=sorted(TYPES), help="kind of transfer (default: all four)")
        command.add_argument("--stage", choices=sorted(STAGES), help="one part of the process")
    rules = commands.add_parser("rules", help="definitions and rules that hold these words, as published")
    rules.set_defaults(func=cmd_rules)
    rules.add_argument("query", nargs="?", help="words such as 'business day', 'after hours' or fraud")
    rules.add_argument("--paragraph", type=positive, help="one numbered paragraph")
    command = commands.add_parser("decision", help="the determination in force, its dates and documents")
    command.set_defaults(func=cmd_decision)
    for command in commands.choices.values():
        command.add_argument("--limit", type=positive, help="most rows to return (default: all)")
        command.add_argument("--json", action="store_true", help="machine-readable output, with every field")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
