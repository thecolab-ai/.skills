#!/usr/bin/env python3
"""How many New Zealanders change mobile or broadband provider, and how the switch went. Commerce Commission figures."""
from __future__ import annotations

import re
from html import unescape
from typing import Any, Iterable
from urllib.parse import urljoin

from frame import Answer, Fail, Parser, get, run

from pdf_text import PdfError, open_pdf, read_pdf
from surveys import read_report

SITE = "https://www.comcom.govt.nz"
RESEARCH = SITE + "/about-us/research/telecommunications-research/"
MONITORING = SITE + "/regulated-industries/telecommunications/monitoring-the-telecommunications-market/annual-monitoring-report/"
HOSTS = ("www.comcom.govt.nz",)
SOURCE = (RESEARCH, "Commerce Commission", "CC BY 4.0")
LINK = re.compile(r'<a\s[^>]*?href="([^"#]+)"[^>]*>(.*?)</a>', re.S | re.I)
SURVEY = re.compile(r"consumer satisfaction (?:monitoring|tracking) report\W*(January|July)\W+(June|December)\s+(\d{4})", re.I)
ANNUAL = re.compile(r"^(20\d\d) (?:Annual )?Telecommunications Monitoring Report\b(?!.*(?:infographic|snapshot))", re.I)
PORTS = re.compile(r"For the year to June (\d{4}), the number of mobile ports per month averaged (\d{1,3}(?:,\d{3})+|\d+)(?=,? |[.](?!\d))[^.]*\.")
GROUPS, SERVICES = ("residential", "sme"), ("mobile", "broadband")
ASKED = {
    "switching": "changed provider in the last 12 months",
    "plans": "changed plan while staying with the same provider in the last 12 months",
}


def text_of(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def main_part(html: str) -> str:
    found = re.search(r"<main\b.*?</main>", html, re.S | re.I)
    return found[0] if found else html


def surveys() -> tuple[list[dict], Any]:
    """Every six-monthly report on the research page, newest first. The page itself is not in date order."""
    reply = get(RESEARCH, HOSTS)
    found = {}
    for href, inner in LINK.findall(main_part(reply.text)):
        title = text_of(inner)
        match = SURVEY.search(title)
        if match:
            first = match[1].lower() == "january"
            if first != (match[2].lower() == "june"):
                continue
            found[match[3], first] = {
                "report": f"{'jan-jun' if first else 'jul-dec'}-{match[3]}", "kind": "six-monthly survey", "title": title,
                "period_end": f"{match[3]}-{'06-30' if first else '12-31'}", "url": urljoin(RESEARCH, unescape(href))}
    if not found:
        raise Fail(6, "the research page lists no satisfaction monitoring reports: its layout has changed")
    return sorted(found.values(), key=lambda r: r["period_end"], reverse=True), reply


def annuals() -> tuple[list[dict], Any]:
    reply = get(MONITORING, HOSTS)
    found = {}
    for href, inner in LINK.findall(main_part(reply.text)):
        title = re.sub(r"\s*\(\s*[\d.]+ [KM]B, PDF\s*\)$|^download ", "", text_of(inner))
        match = ANNUAL.search(title)
        if match and href.lower().endswith(".pdf"):
            found.setdefault(match[1], {"report": match[1], "kind": "annual monitoring report", "title": title,
                                        "period_end": f"{match[1]}-06-30", "url": urljoin(MONITORING, unescape(href))})
    if not found:
        raise Fail(6, "the annual monitoring page lists no reports: its layout has changed")
    return sorted(found.values(), key=lambda r: r["report"], reverse=True), reply


def pdf_of(page_url: str) -> str:
    page = get(page_url, HOSTS)
    link = next((h for h, _ in LINK.findall(main_part(page.text)) if "/assets/" in h and h.lower().endswith(".pdf")), None)
    if not link:
        raise Fail(6, f"the release page has no PDF link: {page_url}")
    return urljoin(page_url, unescape(link))


def fetch_pdf(url: str) -> Any:
    reply = get(url, HOSTS, timeout=60)
    if reply.body.lstrip()[:5] != b"%PDF-":
        raise Fail(6, f"the source did not send a PDF: {url}")
    return reply


def survey(args: Any) -> Answer:
    reports, _ = surveys()
    if args.report == "latest":
        report = reports[0]
    else:
        report = next((r for r in reports if r["report"] == args.report.casefold()), None)
        if not report:
            raise Fail(2, f"no report '{args.report}': choose from latest, {', '.join(r['report'] for r in reports)}")
    url = pdf_of(report["url"])
    reply = fetch_pdf(url)
    try:
        found = read_report(read_pdf(reply.body))
    except PdfError as exc:
        raise Fail(6, f"the report cannot be read ({exc}): open {url}") from exc
    records = [r for r in found["records"] if r["topic"] == args.command]
    if not records:
        why = "is laid out as slides without the switching tables, so its figures are not read here" if report is not reports[0] else "has no switching tables where they are expected"
        raise Fail(7 if report is not reports[0] else 6, f"the {report['report']} report {why}: open {url}")
    wanted = [(g, s) for g in GROUPS for s in SERVICES if args.customers in (g, "all") and args.service in (s, "all")]
    records = [r for r in records if (r["customers"], r["service"]) in wanted]
    problems = found["problems"] + [f"no {g} {s} table was found" for g, s in wanted
                                    if not any((r["customers"], r["service"], r["measure"]) == (g, s, "changed") for r in records)]
    if not records:
        raise Fail(6, f"the tables asked for were not found: open {url}")
    end = max(v["period_end"] for r in records for v in r["values"])
    for group, service in wanted:
        subset = [r for r in records if r["customers"] == group and r["service"] == service]
        if any(v["percent"] is not None and not v["respondents"] for r in subset if r["measure"] != "changed" for v in r["values"]):
            problems.append(f"missing respondent counts for {group} {service}")
        if end == report["period_end"] and any(max(v["period_end"] for v in r["values"]) != end for r in subset):
            problems.append(f"some {group} {service} rows do not reach {end}")
    if end != report["period_end"]:
        problems.append(f"the tables end at {end}, not at the report's own period {report['period_end']}")
    notes = [f"'changed' is the share of those surveyed who {ASKED[args.command]}. Each six-month survey asks about the 12 months before it, so waves overlap and must not be added.",
             "Other rows are the share giving 4 or 5 out of 5, asked only of people who made the change. respondents is how many people that was: small numbers move a lot. null means the question was not asked in that wave.",
             "Weighted survey results by Insights HQ for the Commission. Arrows marking significant changes are pictures and are not read."]
    if args.command == "plans":
        notes.append("Past plan-change figures were revised in the January to June 2026 report to count decision makers only, so do not mix figures from different reports.")
    if any(args.command == "switching" and "changing your" in r["label"] for r in records):
        notes.append("The SME broadband rows are labelled 'changing your broadband plan' in the source, but sit under 'Switching providers' and its question.")
    for record in records:
        record["unit"] = "percent"
    return Answer(records, {"source_url": url, "retrieved_at": reply.retrieved_at, "latest_data": end, "report": report["report"], "release_page": report["url"],
                            "partial": bool(problems), "skipped": len(problems), "skipped_reasons": problems, "notes": notes})


def porting(args: Any) -> Answer:
    report = annuals()[0][0]
    reply = fetch_pdf(report["url"])
    try:
        count, page = open_pdf(reply.body)
        for number in range(count, 0, -1):
            # Superscript footnote numbers sit on rows of their own between lines of text.
            text = " ".join(r["text"] for r in page(number)["rows"] if r["way"] == 0 and not re.fullmatch(r"[\d, ]+", r["text"]))
            found = PORTS.search(text)
            if found:
                break
        else:
            raise Fail(6, f"the newest annual report ({report['title']}) has no sentence giving the monthly porting average: open {report['url']}")
    except PdfError as exc:
        raise Fail(6, f"the report cannot be read ({exc}): open {report['url']}") from exc
    record = {"measure": "mobile numbers ported, monthly average", "value": int(found[2].replace(",", "")), "unit": "ports per month",
              "period": f"year to June {found[1]}", "period_end": f"{found[1]}-06-30", "quote": found[0], "page": number, "report": report["title"]}
    problems = [] if record["period_end"] == report["period_end"] else [f"the sentence covers the year to June {found[1]}, not the report's own year"]
    return Answer([record], {"source_url": report["url"], "retrieved_at": reply.retrieved_at, "latest_data": record["period_end"], "partial": bool(problems),
                             "skipped": 0, "skipped_reasons": problems, "notes": [
        "A port is one number moved between networks. It is not a count of people who switched: some switch without keeping their number, and one business can port many.",
        "The Commission takes this from Telecommunications Forum (TCF) porting activity."]})


def reports(args: Any) -> Answer:
    listed, problems, stamp = [], [], None
    failure = None
    for load, name in ((surveys, "survey"), (annuals, "annual report")):
        try:
            found, reply = load()
            listed += found
            stamp = reply.retrieved_at
        except Fail as exc:
            failure = exc
            problems.append(f"{name} list missing: {exc}")
    if not listed:
        raise failure or Fail(6, "no reports found")
    return Answer(listed, {"retrieved_at": stamp, "latest_data": max(r["period_end"] for r in listed), "partial": bool(problems), "skipped": 0,
                           "skipped_reasons": problems, "notes": ["Survey reports before jul-dec-2025 are slides. switching and plans cannot read their figures: open the link."]})


def show(answer: Answer) -> Iterable[str]:
    last = None
    for row in answer.results:
        if "values" in row:
            head = f"{'Small business (SME)' if row['customers'] == 'sme' else 'Residential'} {row['service']}"
            if head != last:
                yield f"\n{head}" if last else head
                last = head
            yield f"  {row['label']}: " + "; ".join(
                f"{v['survey_period']} {'not asked' if v['percent'] is None else str(v['percent']) + '%'}" + (f" (n={v['respondents']})" if v.get("respondents") else "")
                for v in row["values"])
        elif "quote" in row:
            yield f"{row['value']:,} {row['unit']}, {row['period']}"
            yield f"  \"{row['quote']}\" ({row['report']}, PDF page {row['page']})"
        else:
            yield f"{row['report']}  {row['kind']}: {row['title']}"
            yield f"  {row['url']}"


def build_parser() -> Parser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, words in (("switching", "share who changed provider, and how satisfied they were"), ("plans", "share who changed plan with the same provider")):
        command = commands.add_parser(name, help=words)
        command.add_argument("--customers", choices=[*GROUPS, "all"], default="all", help="sme is businesses with up to 50 staff")
        command.add_argument("--service", choices=[*SERVICES, "all"], default="all")
        command.add_argument("--report", default="latest", help="latest, or a report name such as jul-dec-2025")
        command.set_defaults(handler=survey)
    commands.add_parser("porting", help="mobile numbers moved between networks, monthly average").set_defaults(handler=porting)
    commands.add_parser("reports", help="list the reports and their links").set_defaults(handler=reports)
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build_parser(), lambda args: args.handler(args), show, SOURCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
