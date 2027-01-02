#!/usr/bin/env python3
"""MSD's published service performance: KPIs and appropriation measures from its newest annual report."""
from __future__ import annotations

import re
from typing import Any

import pdf_text
import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-msd-service-performance"
HOSTS = ("www.msd.govt.nz",)
INDEX = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/corporate/annual-report/index.html"
PUBLISHER = "Ministry of Social Development"
LICENCE = "CC BY 4.0 (https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html)"
NOTICE = ("National results for a year to 30 June, not a forecast of how long one application will take. Measures start and stop the clock "
          "differently, so read 'measures' and 'notes' before comparing two of them.")
MARGIN = 13.5  # points between lines of one paragraph. A wider gap starts a new one
VALUE = re.compile(r"New|Not|Achieved|N/A|[-–]$|[-+/$]*\d")
HEAD = re.compile(r"^(?:(?:Output|Other|Capital) (?:expense|expenditure)|Multi-Category Appropriation): (.*)$")
Line = dict[str, Any]


# -- the report ----------------------------------------------------------------------------


class Report:
    """The newest annual report. Only the pages a command needs are read, found from the contents pages."""

    def __init__(self) -> None:
        years: dict[int, str] = {}
        for node in base.fetch_page(INDEX, HOSTS).find("a[href]"):
            target = base.absolute(INDEX, node.get("href"))
            if match := re.search(r"/annual-report/(20\d\d)/index\.html$", target):
                years[int(match[1])] = target
        if not years:
            raise SkillError(6, f"No annual report is linked on {INDEX}")
        self.year = max(years)
        links = {base.absolute(years[self.year], a.get("href")) for a in base.fetch_page(years[self.year], HOSTS).find("a[href]")
                 if "full" in base.plain(base.words(a)) and a.get("href").lower().endswith(".pdf")}
        if len(links) != 1:
            raise SkillError(6, f"Expected one full {self.year} annual report PDF on {years[self.year]} but found {len(links)}")
        self.url, self.faults = links.pop(), []
        self.body = base.fetch(self.url, HOSTS)
        opening = [line["text"] for page in self.read(range(1, 8), footer=True).values() for line in page]
        if not any(f"Annual Report {self.year}" in text for text in opening):
            raise SkillError(6, f"The PDF does not say it is the {self.year} annual report: {self.url}")
        self.contents = [(base.clean(m[1]), int(m[2])) for text in opening
                         if (m := re.match(r"(.+?)(?:[ .|]*\.{3}[ .|]*|\s*\|\s*)(\d{1,3})$", text))]

    @property
    def period(self) -> str:
        return f"Year to 30 June {self.year}"

    def read(self, wanted: range, footer: bool = False) -> dict[int, list[Line]]:
        """{page number: lines}. A page that cannot be read is a named gap, not silence."""
        try:
            pages = pdf_text.read_pdf(self.body, wanted)
        except pdf_text.PdfError as exc:
            raise SkillError(6, f"The annual report PDF could not be read ({exc}): {self.url}") from exc
        out = {}
        for page in pages:
            out[page["page"]] = [{"y": r["y"], "starts": r["starts"], "ends": r["ends"], "cells": [tidy(c[0]) for c in r["cells"]],
                                  "text": tidy(" | ".join(c[0] for c in r["cells"]))} for r in page["rows"] if footer or r["y"] > 50]
            if page["unreadable"] and "picture" not in page["unreadable"]:
                self.faults.append(f"Page {page['page']} could not be read: {page['unreadable']}")
        return out

    def section(self, title: str, skip: str = r"^$") -> range:
        """Pages from a contents entry to the next entry, which must not match *skip*."""
        for i, (name, first) in enumerate(self.contents):
            if re.search(title, name, re.I):
                last = next((n for later, n in self.contents[i + 1:] if n > first and not re.search(skip, later, re.I)), first + 40)
                return range(first, last)
        raise SkillError(6, f"The annual report's contents no longer list the pages this skill reads: {self.url}")

    def answer(self, rows: list[dict[str, Any]], known: int, **extra: Any) -> Answer:
        age = (base.today().year - self.year) * 12 + base.today().month - 6
        old = [f"The newest report found is for the year to June {self.year}, {age} months ago. Look for a newer one on {INDEX}"] if age > 17 else []
        return Answer(rows, source_url=self.url, latest_data=self.period, warnings=old + self.faults, skipped=len(self.faults), notice=NOTICE,
                      index_url=INDEX, empty=f"None of the {known} published here matches", **extra)


def tidy(text: str) -> str:
    for joined, letters in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("ﬃ", "ffi"), ("ﬄ", "ffl")):
        text = text.replace(joined, letters)
    return base.clean(text)


def join(lines: list[str]) -> str:
    """Printed lines as running text. A line that ends in a hyphen joins the next one."""
    return re.sub(r"(?<=\w)- (?=[a-z])", "-", " ".join(filter(None, lines))).strip()


def paragraphs(lines: list[Line]) -> list[str]:
    out: list[list[str]] = []
    last = None
    for line in lines:
        if last is None or last - line["y"] > MARGIN or last < line["y"] or re.match(r"(?:Note|Disclosure) \d+:", line["text"]):
            out.append([])
        out[-1].append(line["text"].replace(" | ", " "))
        last = line["y"]
    return [join(p) for p in out]


def notes(lines: list[Line]) -> dict[str, str]:
    """{'Note 1': its text} from the footnotes under a table. Bulleted parts stay with their note."""
    found: dict[str, str] = {}
    last = None
    for text in paragraphs(lines):
        if match := re.match(r"((?:Note|Disclosure) \d+): (.*)$", text):
            last = match[1]
            found[last] = match[2]
        elif last and text.startswith("•"):
            found[last] += " " + text
        else:
            last = None
    return found


def cited(text: str) -> list[str]:
    """The notes a label points to: '(Disclosure 1 and Notes 1, 2 and 3)' is four of them."""
    out = []
    for bracket in re.findall(r"\(((?:Notes?|Disclosures?) [^)]*)\)", text):
        kind = ""
        for word, number in re.findall(r"(Note|Disclosure)|(\d+)", bracket):
            kind = word or kind
            if number:
                out.append(f"{kind} {number}")
    return out


def with_notes(label: str, known: dict[str, str]) -> tuple[str, dict[str, str]]:
    return base.clean(re.sub(r"\s*\((?:Notes?|Disclosures?) [^)]*\)", "", label)), {n: known[n] for n in cited(label) if n in known}


def matching(rows: list[dict[str, Any]], query: str | None, fields: tuple[str, ...]) -> list[dict[str, Any]]:
    if query is None:
        return rows
    words = base.plain(query).split()
    if not words:
        raise SkillError(2, "--query needs a word to look for")
    return [r for r in rows if all(w in base.plain(" ".join(str(r.get(f, "")) for f in fields)) for w in words)]


# -- key performance indicators --------------------------------------------------------------


def kpis(args: Any) -> Answer:
    report = Report()
    pages = report.read(report.section(r"key performance indicators"))
    rows: list[dict[str, Any]] = []
    impact, foot = "", []
    for number, lines in pages.items():
        head = next((x for x in lines if len(re.findall(r"20\d\d/\d\d", x["text"])) == 3), None)
        foot += lines
        if head is None:
            continue
        years = [(re.search(r"20\d\d/\d\d", c)[0], s) for c, s in zip(head["cells"], head["starts"]) if re.search(r"20\d\d/\d\d", c)]
        standard = next((s for c, s in zip(head["cells"], head["starts"]) if re.match(r"standard|Direction", c)), None)
        expected = [f"{y - 1}/{y % 100:02d}" for y in range(report.year - 2, report.year + 1)]
        if standard is None or [year for year, _ in years] != expected:
            raise SkillError(6, f"The KPI table on page {number} has changed: {report.url}")
        edges = [0, standard - 4, *(s - 4 for _, s in years), years[-1][1] + 75]
        item: dict[str, Any] | None = None
        prose: list[Line] = []
        for line in lines[lines.index(head) + 1:]:
            wide = len(line["cells"]) == 1 and line["starts"][0] < edges[1] and line["ends"][0] > edges[2]
            if match := re.match(r"Impact statement: (.*)", line["text"]):
                impact = match[1]
            elif match := re.match(r"KPI (\d+)\. (.*)", line["cells"][0]):
                item = {"kpi": int(match[1]), "label": [], "standard": [], "years": [[], [], []], "prose": [], "impact": impact, "page": number}
                rows.append(item)
                line = {**line, "cells": [match[2], *line["cells"][1:]]}
            if item is None or line["text"].startswith("Impact statement"):
                item = None if line["text"].startswith("Impact statement") else item
                continue
            if wide and not item["label"]:
                item["label"].append(line["cells"][0])  # a qualitative KPI: a title across the table, then words
            elif wide or item["prose"]:
                item["prose"].append(line)
            if wide or item["prose"]:
                continue
            for cell, start in zip(line["cells"], line["starts"]):
                column = sum(start >= edge for edge in edges[1:])
                target = item["label"] if column == 0 else item["standard"] if column == 1 else item["years"][column - 2] if column < 5 else []
                target.append(cell)
    known = notes(foot)
    out = []
    for item in rows:
        results = []
        qualitative = join(item["label"]).startswith("Qualitative")
        for (year, _), cells in zip(years, item["years"]):
            text = " ".join(cells)
            groups = re.findall(r"([A-Z][A-Za-zĀāĒēĪīŌōŪū ]+):\s*([^:]+?)(?=\s+[A-Z][A-Za-zĀāĒēĪīŌōŪū ]+:|$)", text)
            if not groups and not qualitative:
                report.faults.append(f"KPI {item['kpi']}: the {year} result could not be read (page {item['page']})")
            results += [{"year": year, "group": g.strip(), "result": r.strip()} for g, r in groups]
        name, attached = with_notes(join(item["label"]), known)
        out.append({"kpi": item["kpi"], "name": name, "impact": item["impact"], "standard_or_direction": join(item["standard"]), "results": results,
                    **({"described_in_words": True} if qualitative else {}), "measures": next(iter(paragraphs(item["prose"])), None), "notes": attached, "page": item["page"], "url": f"{report.url}#page={item['page']}"})
    numbers = [r["kpi"] for r in out]
    if not out or numbers[0] != 1:
        raise SkillError(6, f"No KPIs could be read from the annual report: {report.url}")
    stated = re.search(r"\bWe use (\d{1,3}) KPIs\b", " ".join(line["text"] for line in foot))
    count = int(stated[1]) if stated else max(numbers)
    if gaps := sorted(set(range(1, count + 1)) - set(numbers)):
        report.faults.append(f"KPIs not read: {', '.join(map(str, gaps))}")
    chosen = matching(out, args.query, ("kpi", "name", "impact", "measures"))
    return report.answer(chosen, len(out), kpis_in_report=count if stated else len(out))


# -- measures for each appropriation ----------------------------------------------------------


def table(lines: list[Line], number: int, year: int) -> tuple[int, dict[str, float]] | None:
    """(index after the headings, column edges) of a page's measure table."""
    for i, line in enumerate(lines):
        if {"Standard", "Actual"} <= set(line["cells"]):
            at = dict(zip(line["cells"], line["starts"]))
            above = " ".join(x["text"] for x in lines[max(0, i - 4):i])
            if f"{year - 1}/{year % 100}" in above and f"{year - 2}/{(year - 1) % 100}" in above and "Measure" in above:
                return i + 1, {"standard": at["Standard"] - 25, "actual": (at["Standard"] + at["Actual"]) / 2 + 12, "status": at.get("Status", at["Actual"] + 60) - 8}
    return None


def measures(args: Any) -> Answer:
    report = Report()
    wanted = [*report.section(r"performance information on appropriations", r"^Vote ")]
    lines = report.read(range(wanted[0], wanted[-1] + 1))
    try:
        extra = report.section(r"^Report 20\d\d$|non-departmental appropriations report")
        lines |= report.read(range(extra[0], extra[0] + 20))
    except SkillError:
        report.faults.append("The non-departmental appropriations report at the end was not found, so its measures are missing")
    parts: list[dict[str, Any]] = []
    measure: dict[str, Any] | None = None
    heading = ""
    lead: list[str] = []
    for number, page in lines.items():
        for i, line in enumerate(page):
            if title := HEAD.match(line["text"]):
                name = [title[1]]
                for below in page[i + 1:i + 4]:
                    if re.match(r"Appropriation Minister|This |Scope |Overarching", below["text"]):
                        break
                    name.append(below["text"])
            elif line["text"].startswith("Scope of appropriation: This appropriation") and not any(HEAD.match(x["text"]) for x in page[:i]):
                name = [x["text"] for x in page[:i] if not re.match(r"Appropriation Minister|Vote |Non-departmental", x["text"])]
            else:
                name = []
            if name:
                parts.append({"name": join(name).replace(" | ", " "), "measures": [], "foot": [], "counted": None, "page": number})
                heading, measure = "", None
            if parts and (match := re.search(r"Achieved (\d+) out of (\d+) performance measure", line["text"])):
                parts[-1]["counted"] = int(match[2])
        found = table(page, number, report.year)
        if not parts:
            continue
        if found is None:
            parts[-1]["foot"] += page
            continue
        start, edges = found
        rest = page[start:]
        stop = next((i for i, x in enumerate(rest) if re.match(r"(?:Note|Disclosure) \d+:|The following information is provided|Financial information", x["text"])), len(rest))
        parts[-1]["foot"] += rest[stop:]
        for i, line in enumerate(rest[:stop]):
            left = [(c, x) for c, x in zip(line["cells"], line["starts"]) if x < edges["standard"]]
            tail = [(c, x) for c, x in zip(line["cells"], line["starts"]) if x >= edges["standard"]]
            first, text = line["starts"][0], " ".join(c for c, _ in left)
            words = " ".join(c for c, _ in left[1:])  # the measure column, when the line also has one for last year's result
            apart = i > 0 and rest[i - 1]["y"] - line["y"] > MARGIN
            two = first < 112 and len(left) > 1 and 105 <= left[1][1] < 140
            if two and VALUE.match(left[0][0]) and (apart or i == 0 or re.search(r"\d", left[0][0])):
                if words.startswith("•") and lead:
                    words = f"{join(lead)} {words[1:].strip()}"
                else:
                    lead = []
                measure = {"before": [left[0][0]], "text": [words], "standard": [], "actual": [], "heading": heading, "page": number}
                parts[-1]["measures"].append(measure)
            elif two and measure and not apart:  # "New" over "measure", or "17" over "working" over "days"
                measure["before"].append(left[0][0])
                measure["text"].append(words)
            elif 105 <= first < 140 and (measure or lead):
                if apart and not tail:  # words that lead into bulleted measures
                    lead, measure = [text], None
                elif measure:
                    measure["text"].append(text)
                else:
                    lead.append(text)
            elif measure and first >= edges["standard"]:
                pass
            else:
                gap = rest[i + 1]["y"] if i + 1 < len(rest) else 0
                alone = (i == 0 or rest[i - 1]["y"] - line["y"] > MARGIN) and line["y"] - gap > MARGIN
                if alone and text and not text.endswith(".") and not tail:
                    heading = with_notes(text, {})[0]
                measure, lead = None, []
                continue
            for cell, begin in tail if measure else []:
                if begin < edges["actual"]:
                    measure["standard"].append(cell)
                elif begin < edges["status"]:
                    measure["actual"].append(cell)
    out = []
    now, before = f"{report.year - 1}/{report.year % 100}", f"{report.year - 2}/{(report.year - 1) % 100}"
    for part in parts:
        known = notes(part["foot"])
        got = part["measures"]
        if part["counted"] is not None and part["counted"] != len(got):
            report.faults.append(f"{part['name']}: the report counts {part['counted']} measures and {len(got)} were read (from page {part['page']})")
        for item in got:
            text, attached = with_notes(join(item["text"]), known)
            row = {"measure": text, "appropriation": part["name"], "heading": item["heading"] or None, "previous_year": before, "previous_actual": base.clean(" ".join(item["before"])).replace("New measure", "new measure"),
                   "year": now, "standard": " ".join(item["standard"]) or None, "actual": " ".join(item["actual"]) or None, "notes": attached,
                   "page": item["page"], "url": f"{report.url}#page={item['page']}"}
            if row["standard"] is None or row["actual"] is None:
                report.faults.append(f"A figure is missing for {text[:70]!r} (page {item['page']})")
            out.append(row)
    if len(out) < 10:
        raise SkillError(6, f"The performance measures could not be read from the annual report: {report.url}")
    chosen = matching(out, args.query, ("measure", "appropriation", "heading"))
    return report.answer(chosen, len(out), measures_in_report=len(out))


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="MSD service performance from its newest annual report")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("kpis", kpis, "key performance indicators, three years, with Māori and Pacific results"),
                            ("measures", measures, "accuracy, timeliness and other measures: standard, actual and the year before")):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        command.add_argument("--query", help="words that must all be in the measure or its heading, such as 'student loan'")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=INDEX, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
