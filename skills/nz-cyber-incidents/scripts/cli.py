#!/usr/bin/env python3
"""Cyber incidents and losses reported to New Zealand's National Cyber Security Centre (NCSC), by quarter."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-cyber-incidents"
HOSTS = ("www.ncsc.govt.nz",)
INDEX = "https://www.ncsc.govt.nz/insights-and-research/insights-reports/"
PUBLISHER = "National Cyber Security Centre (NCSC), New Zealand"
LICENCE = "CC BY 4.0 (https://www.ncsc.govt.nz/legal-privacy-and-copyright/)"
NOTICE = "Incidents reported to the NCSC, not all cyber crime in New Zealand. Losses are what people reported, in New Zealand dollars, rounded by the NCSC."
STALE_DAYS = 240  # a report comes about two months after its quarter ends
ENDS = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4}
BREAKDOWNS = {
    "category": "type of incident",
    "scam-type": "type of scam or fraud (published to Quarter 2 2025)",
    "individuals": "type of incident, individuals only",
    "organisations": "type of incident, organisations only",
    "sector": "business sector",
    "age": "age band of individuals, number of reports",
    "loss-by-age": "age band of individuals, money lost",
    "loss-size": "size of loss in dollars, number of incidents",
}


def name(quarter: tuple[int, int]) -> str:
    return f"{quarter[0]}-Q{quarter[1]}"


def end(quarter: tuple[int, int]) -> date:
    return date(quarter[0], *ENDS[quarter[1]])


def reports() -> dict[tuple[int, int], str]:
    """{(year, quarter): report link}, newest first."""
    found: dict[tuple[int, int], str] = {}
    title = ""
    for node in base.fetch_page(INDEX, HOSTS).root.walk():
        classes = node.get("class").split()
        if "report-links__item-title" in classes:
            title = base.words(node)
        elif node.tag == "a" and "report-links__item-link" in classes:
            own = base.words(node)
            for text in (own, title if base.plain(own) == "read more" else ""):
                if match := re.search(r"quarter (one|two|three|four)\b.*?(20\d\d)", base.plain(text)):
                    if not node.get("href").strip():
                        raise SkillError(6, f"Missing quarterly report link for {text}")
                    found.setdefault((int(match[2]), NUMBERS[match[1]]), base.absolute(INDEX, node.get("href")))
                    break
            else:
                if "quarter" in base.plain(own + " " + title + " " + node.get("href")):
                    raise SkillError(6, f"Unreadable quarterly report listing on {INDEX}: {title or own}")
            title = ""
    if not found:
        raise SkillError(6, f"No quarterly reports could be found on {INDEX}")
    return dict(sorted(found.items(), reverse=True))


def count(text: str) -> int | None:
    return int(text.replace(",", "")) if re.fullmatch(r"\d{1,3}(?:,\d{3})+|\d+", text) else None


class Data:
    """The 'closer look at our numbers' page of one quarter."""

    def __init__(self, wanted: str | None) -> None:
        listed = reports()
        self.quarter = next(iter(listed))
        self.warnings: list[str] = []
        self.skipped = 0
        age = (base.today() - end(self.quarter)).days
        if wanted is None and age > STALE_DAYS:
            self.warnings.append(f"The newest report is for {name(self.quarter)}, which ended {age} days ago. Look for a newer one on {INDEX}")
        if wanted is not None:
            match = re.fullmatch(r"(20\d\d)[- ]?q([1-4])|q([1-4])[- ]?(20\d\d)", wanted.strip().lower())
            if not match:
                raise SkillError(2, f"{wanted!r} is not a quarter. Use the form {name(self.quarter)}")
            self.quarter = (int(match[1] or match[4]), int(match[2] or match[3]))
            if self.quarter not in listed:
                raise SkillError(2, f"There is no report for {name(self.quarter)}. Reports: {', '.join(map(name, listed))}")
        report = listed[self.quarter]
        # Some reports keep their list of sections in a <template>, which find() leaves out
        links = {base.absolute(report, a.get("href")).split("#")[0] for a in base.fetch_page(report, HOSTS).root.walk()
                 if a.tag == "a" and "our-numbers" in a.get("href") and base.absolute(report, a.get("href")).startswith(report)}
        if not links:
            code = 7 if self.quarter < (2024, 2) else 6
            raise SkillError(code, f"The {name(self.quarter)} report has no page of data tables this skill can read. Open it at {report}")
        if len(links) > 1:
            raise SkillError(6, f"The {name(self.quarter)} report links more than one page of data tables: {report}")
        self.url = links.pop()
        self.read(base.fetch_page(self.url, HOSTS))

    def read(self, page: Any) -> None:
        """Sort the page's tables by the heading above each and by their column names."""
        self.tables: dict[str, list[list[str]]] = {}
        self.text: dict[str, str] = {}
        self.types_of_loss: dict[str, str] = {}
        section = sub = ""
        inside = 0
        for node in page.root.walk():
            if node.tag in ("h1", "h2", "h3", "h4"):
                text = base.words(node)
                if node.tag == "h2" and text:
                    section, sub = base.plain(text), ""
                elif text:
                    sub = base.plain(text)
                if "types of loss" in section and (m := re.fullmatch(r"([A-Z][a-z ]+): (<?[\d,]+) incidents?|(<?[\d,]+) ([A-Z][a-z ]+)", text)):
                    self.types_of_loss[m[1] or m[4]] = m[2] or m[3]
            elif node.tag == "table":
                rows = base.grid(node)
                inside = sum(1 for n in node.walk() if n.tag == "p")
                if key := self.which(section, sub, rows[0] if rows else []):
                    if key in self.tables:
                        self.fault(f"The page has two tables of {key}. The first was used")
                    else:
                        self.tables[key] = rows
            elif node.tag in ("p", "ul") and section:
                if inside and node.tag == "p":  # a paragraph inside a table cell
                    inside -= 1
                    continue
                self.text[section] = base.clean(f"{self.text.get(section, '')} {base.words(node)}")
        opening = self.text.get("incidents and referrals", "")
        first = {1: "1 January", 2: "1 April", 3: "1 July", 4: "1 October"}[self.quarter[1]]
        last = end(self.quarter)
        stated = re.search(rf"(?:Between|From) {first}(?: {last.year})? (?:and|to) {last.day} {last:%B} {last.year}, a total of ([\d,]+) incidents", opening)
        if not stated or count(stated[1]) is None:
            raise SkillError(6, f"The page does not give the total for {name(self.quarter)} where expected: {self.url}")
        self.total = count(stated[1])
        self.opening = opening
        self.series = self.history()
        rows = [r for r in self.series if r["quarter"] == name(self.quarter)]
        if rows and rows[0]["incidents"] not in (None, self.total):
            self.warnings.append(f"The report's text gives {self.total:,} incidents for {name(self.quarter)} and its table gives {rows[0]['incidents']}")
        kinds = self.tables.get("category")
        counts = [count(r[1]) if len(r) == 2 else None for r in kinds[1:]] if kinds else []
        # A suppressed count is unknown. A sum treating it as zero would be misleading.
        added = sum(counts) if counts and None not in counts else None
        # Only incident counts can explain the gap, never dates or referral counts.
        stated_numbers = {count(n) for n in re.findall(r"([\d,]+) (?:reports|incidents)\b", opening)}
        ordinary = re.search(r"([\d,]+) reports did not require specialist", opening)
        expected = count(ordinary[1]) if ordinary else self.total
        self.mismatch = None
        if added is not None and added != expected and (ordinary or not {added, self.total - added} & stated_numbers):
            self.mismatch = f"The incident types add to {added:,}, which does not match the stated count of {expected:,}"

    @staticmethod
    def which(section: str, sub: str, head: list[str]) -> str | None:
        columns = [base.plain(c) for c in head]
        if len(columns) == 3 and columns[:2] == ["year", "quarter"]:
            return {"incidents": "incidents", "loss value": "losses"}.get(columns[2])
        if len(columns) != 2:
            return None
        if columns[0] == "age band":
            return "loss-by-age" if "loss" in sub or "loss" in columns[1] else "age"
        if columns[0].endswith("loss"):
            return "loss-size"
        for words, key in (("reporting by sector", "sector"), ("affecting individuals", "individuals"), ("affecting organisations", "organisations"),
                           ("scam", "scam-type"), ("breakdown by", "category")):
            if words in section:
                return key
        return None

    def fault(self, text: str) -> None:
        self.skipped += 1
        self.warnings.append(text)

    def history(self) -> list[dict[str, Any]]:
        rows: dict[tuple[int, int], dict[str, Any]] = {}
        for key, field in (("incidents", "incidents"), ("losses", "direct_financial_loss")):
            if key not in self.tables:
                raise SkillError(6, f"The table of {key} by quarter is missing from {self.url}")
            for cells in self.tables[key][1:]:
                if len(cells) != 3:
                    self.fault(f"Skipped a malformed row of {key} by quarter: {cells}")
                    continue
                year, quarter, value = cells
                match = re.fullmatch(r"(?:Q|Quarter )?([1-4])", quarter.strip(), re.I)
                good = count(value) if key == "incidents" else (value if re.fullmatch(r"<?\$[\d,.]+[MK]?", value) else None)
                if not match or not re.fullmatch(r"20\d\d", year) or good is None:
                    text = f"Skipped an unreadable row of {key} by quarter: {year} {quarter} {value}"
                    if text not in self.warnings:
                        self.fault(text)
                    continue
                when = (int(year), int(match[1]))
                rows.setdefault(when, {"quarter": name(when), "quarter_ended": end(when).isoformat(), "incidents": None, "direct_financial_loss": None})[field] = good
        if not rows:
            raise SkillError(6, f"No history rows could be read from {self.url}")
        missing = 0
        if self.quarter not in rows:
            missing += 1
            self.warnings.append(f"No history row for {name(self.quarter)}")
        for when, row in rows.items():
            if row["incidents"] is None or row["direct_financial_loss"] is None:
                missing += 1
                self.warnings.append(f"Incomplete history for {name(when)}")
        self.skipped = max(self.skipped, missing)
        return [rows[k] for k in sorted(rows, reverse=True)]

    def answer(self, rows: list[dict[str, Any]], **extra: Any) -> Answer:
        return Answer(rows, source_url=self.url, latest_data=end(self.quarter).isoformat(), warnings=self.warnings, skipped=self.skipped,
                      quarter=name(self.quarter), **extra, notice=NOTICE)


def summary(args: Any) -> Answer:
    data = Data(args.quarter)
    row = next((r for r in data.series if r["quarter"] == name(data.quarter)), None)
    if row is None:
        raise SkillError(6, f"The page has no row for {name(data.quarter)}: {data.url}")
    referrals = {base.clean(m[2]): int(m[1].replace(",", "")) for m in re.finditer(
        r"([\d,]+)(?: \(<?[\d.]+%\))? (?:was|were) (?:referred to|responded to directly by) (?:the )?(.+?)(?=[,.;]? ?•? [\d,]+ (?:\(|was|were)|[,.]? The NCSC may|\.? *$)", data.opening)}
    if not referrals:
        data.fault("The numbers referred to other agencies could not be read")
    if len(data.types_of_loss) != 6:
        data.fault(f"Only {len(data.types_of_loss)} of 6 counts by type of loss could be read. See the page")
    return data.answer([{**row, "incidents": data.total, "handled_by_or_referred_to": referrals, "incidents_with_each_type_of_loss": data.types_of_loss or None}],
                       population=re.split(r"(?<=[a-z])\. |Of (?:these|the total incidents):", data.opening)[0].strip(" ."))


def history(args: Any) -> Answer:
    data = Data(None)
    return data.answer(data.series, revised="Earlier quarters are as restated in the newest report. They can differ from the report of the time")


def breakdown(args: Any) -> Answer:
    data = Data(args.quarter)
    if args.by not in data.tables:
        there = [k for k in BREAKDOWNS if k in data.tables]
        if not there:
            raise SkillError(6, f"No breakdown could be read from {data.url}")
        raise SkillError(7, f"The {name(data.quarter)} report has no table of {args.by}. It has: {', '.join(there)}")
    if args.by == "category" and data.mismatch:
        data.warnings.append(data.mismatch)
    _head, *body = data.tables[args.by]
    group = {"sector": "sector", "age": "age_band", "loss-by-age": "age_band", "loss-size": "loss_in_dollars"}.get(args.by, "type")
    rows = []
    for cells in body:
        if len(cells) != 2:
            data.fault(f"Skipped a malformed row of {args.by}: {cells}")
            continue
        label, value = cells
        if args.by == "loss-by-age":
            if re.fullmatch(r"<?\$?[\d,.]+[MK]?", value) and label:
                rows.append({group: label, "loss": re.sub(r"^(<?)\$?", r"\1$", value)})
                continue
        elif label and re.fullmatch(r"<\s?\d+", value):
            rows.append({group: label, "reports": None, "as_published": value})
            continue
        elif label and count(value) is not None:
            rows.append({group: label, "reports": count(value)})
            continue
        data.fault(f"Skipped an unreadable row: {label or 'no name'} {value}")
    if not rows:
        raise SkillError(6, f"The table of {args.by} has no readable rows: {data.url}")
    section = next((t for k, t in data.text.items() if {"category": "breakdown by", "scam-type": "scam", "individuals": "affecting individuals", "organisations":
                    "affecting organisations", "sector": "by sector", "age": "by age", "loss-by-age": "by age"}.get(args.by, "direct financial loss") in k), "")
    return data.answer(rows, breakdown=BREAKDOWNS[args.by], total_incidents_in_quarter=data.total, about=section[:700] or None)


def quarters(args: Any) -> Answer:
    listed = reports()
    rows = [{"quarter": name(q), "quarter_ended": end(q).isoformat(), "tables_readable": q >= (2024, 2), "url": url} for q, url in listed.items()]
    return Answer(rows, source_url=INDEX, latest_data=rows[0]["quarter_ended"])


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="Cyber incidents and losses reported to New Zealand's NCSC")
    commands = parser.add_subparsers(dest="command", required=True)
    for word, run, text in (("summary", summary, "one quarter's total, loss, referrals and types of loss"), ("history", history, "total incidents and loss for each recent quarter"),
                            ("breakdown", breakdown, "one quarter split by type, age, sector or size of loss"), ("quarters", quarters, "the quarterly reports there are")):
        command = commands.add_parser(word, help=text, description=text)
        command.set_defaults(run=run)
        if word == "breakdown":
            command.add_argument("by", choices=list(BREAKDOWNS), help="; ".join(f"{k}: {v}" for k, v in BREAKDOWNS.items()))
        if word in ("summary", "breakdown"):
            command.add_argument("--quarter", help="such as 2026-Q3 (default the newest)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=INDEX, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
