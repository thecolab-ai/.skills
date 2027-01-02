#!/usr/bin/env python3
"""IPONZ Journal publication dates, the registration date listed for each issue, and recent issue PDFs."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime  # noqa: E402
from page_reader import blocks, content, table_rows  # noqa: E402
from runtime import InputError, Parser, answer, fetch_page, plain, positive, run  # noqa: E402

HOST = "www.iponz.govt.nz"
PAGE = "https://www.iponz.govt.nz/about-iponz/the-journal/"
OWNER = "Intellectual Property Office of New Zealand"
TERMS = ("Crown copyright, IPONZ. Free for personal or in-house use if accurate, current and acknowledged: "
         "https://www.iponz.govt.nz/about-iponz/copyright/")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def read_date(text: str) -> date:
    """'22 Febuary 2019' is read by day, first three letters of the month and year."""
    m = re.fullmatch(r"(\d{1,2}) ([A-Za-z]{3,9}) (\d{4})", text.strip())
    if not m or m[2][:3].lower() not in MONTHS:
        raise ValueError(f"date {text!r} not understood")
    return date(int(m[3]), MONTHS.index(m[2][:3].lower()) + 1, int(m[1]))


def documents(area):
    """The general information PDFs linked on the page, by issue number."""
    found, skipped = {}, []
    for link in area.all("a"):
        url = urljoin(PAGE, link.attrs.get("href", ""))
        parts, text = urlparse(url), link.text()
        if not parts.path.startswith("/assets/pdf/journal/"):
            continue
        m = re.match(r"([A-Z][a-z]+ \d{4}) \W+ Journal (\d{4})\b", text)
        if not m or parts.hostname != HOST or parts.scheme != "https":
            skipped.append(f"document link {text[:80]!r} not understood")
        elif int(m[2]) in found and found[int(m[2])]["document_url"] != url:
            skipped.append(f"Journal {m[2]}: two different documents linked")
        else:
            found[int(m[2])] = {"journal": int(m[2]), "month": m[1], "title": text, "document_url": url}
    return found, skipped


def parse(page: str, today: date):
    area = content(page)
    tables = [table_rows(node) for kind, node in blocks(area) if kind == "table"]
    calendars = [t for t in tables if t and [plain(c.text()) for c in t[0]] == ["journal no.", "publication date", "registration"]]
    if len(calendars) != 1:
        raise ValueError(f"expected one publication dates table, found {len(calendars)}")
    pdfs, skipped = documents(area)
    issues, clashes = {}, set()
    for number, cells in enumerate(calendars[0][1:], 1):
        texts = [c.text() for c in cells]
        try:
            if len(texts) != 3 or not re.fullmatch(r"\d{4}", texts[0]):
                raise ValueError(f"cells {texts}")
            published = read_date(texts[1])
        except ValueError as exc:
            skipped.append(f"calendar row {number}{' (Journal ' + texts[0] + ')' if texts and texts[0] else ''}: {exc}")
            continue
        issue = int(texts[0])
        row = {"journal": issue, "publication_date": published.isoformat(), "publication_text": texts[1],
               "registration_date": None, "registration_text": texts[2], "registration_problem": None}
        try:
            registered = read_date(texts[2])
            if registered < published:
                raise ValueError("IPONZ lists a registration date earlier than publication, so it is probably a misprint")
            row["registration_date"] = registered.isoformat()
        except ValueError as exc:
            row["registration_problem"] = str(exc)
        pdf = pdfs.get(issue)
        row["state"] = "scheduled" if published > today else "published" if pdf else "date passed"
        row["document_url"] = pdf["document_url"] if pdf else None
        if issue in issues and issues[issue] != row:
            clashes.add(issue)
        issues[issue] = row
    for issue in sorted(clashes):
        del issues[issue]
        skipped.append(f"Journal {issue}: listed twice with different dates")
    if not issues:
        raise ValueError("no issue in the publication dates table could be read. " + "; ".join(skipped[:3]))
    cut_off = next((n.text() for kind, n in blocks(area) if kind == "p" and "cut off date" in n.text().lower()), None)
    return sorted(issues.values(), key=lambda r: r["journal"], reverse=True), pdfs, cut_off, skipped


def load():
    today = nztime.now().date()
    issues, pdfs, cut_off, skipped = parse(fetch_page(PAGE, HOST), today)
    facts = {"today_nz": today.isoformat(), "calendar_first_issue": issues[-1]["journal"],
             "calendar_last_issue": issues[0]["journal"], "calendar_ends": max(r["publication_date"] for r in issues),
             "cut_off_statement": cut_off}
    past = [r["publication_date"] for r in issues if r["publication_date"] <= today.isoformat()]
    return issues, pdfs, skipped, max(past, default=None), facts


def finish(rows, skipped, latest, facts, **more):
    notes = ["Dates are IPONZ's expected publication dates. A scheduled issue can still move."] if any(
        r.get("state") == "scheduled" for r in rows) else []
    if any(r.get("state") == "date passed" for r in rows):
        notes.append("'date passed' means the listed date has gone by and the page links no document. It links recent issues only.")
    return answer(rows, source_url=PAGE, latest=latest, skipped=skipped, notes=notes, **facts, **more)


def show_next(args):
    issues, _, skipped, latest, facts = load()
    ahead = [r for r in reversed(issues) if r["state"] == "scheduled"]
    if not ahead:
        raise ValueError(f"IPONZ's calendar ends on {facts['calendar_ends']} and lists no later issue")
    found = finish(ahead[:args.count], skipped, latest, facts, scheduled_issues=len(ahead), truncated=len(ahead) > args.count)
    for row in issues:
        if row["publication_date"] == facts["today_nz"]:  # neither "next" nor certain to be out yet
            found["facts"]["notes"].insert(0, f"Journal {row['journal']} is due today, {row['publication_text']}, and the page "
                                           + ("already links its document." if row["document_url"] else "links no document for it yet."))
    return found


def show_issue(args):
    issues, _, skipped, latest, facts = load()
    rows = [r for r in issues if r["journal"] == args.number]
    if not rows:
        problem = [s for s in skipped if f"Journal {args.number}" in s]
        if problem:
            raise ValueError(problem[0])
        raise InputError(f"Journal {args.number} is not in IPONZ's calendar, which runs from "
                         f"{facts['calendar_first_issue']} to {facts['calendar_last_issue']}")
    return finish(rows, [], latest, facts)


def show_year(args):
    issues, _, skipped, latest, facts = load()
    rows = [r for r in reversed(issues) if r["publication_date"].startswith(f"{args.year}-")]
    if not rows:
        raise InputError(f"IPONZ's calendar has no issue published in {args.year}. It runs from "
                         f"{issues[-1]['publication_date']} to {facts['calendar_ends']}")
    return finish(rows, skipped, latest, facts)


def show_documents(args):
    _, pdfs, skipped, latest, facts = load()
    if not pdfs:
        raise ValueError("no general information PDFs are linked on the page")
    return finish(sorted(pdfs.values(), key=lambda r: r["journal"], reverse=True), skipped, latest, facts)


def render(args, payload):
    meta = payload["meta"]
    print(f"IPONZ Journal calendar (today is {meta['today_nz']} in New Zealand)")
    for row in payload["results"]:
        if args.command == "documents":
            print(f"{row['title']}: {row['document_url']}")
            continue
        listed = row["registration_date"] or f"{row['registration_text']!r} ({row['registration_problem']})"
        print(f"Journal {row['journal']} | {row['state']} | publication {row['publication_date']} | registration {listed}"
              + (f" | {row['document_url']}" if row["document_url"] else ""))
    if meta["cut_off_statement"]:
        print("IPONZ says:", meta["cut_off_statement"])


def year(value):
    if not re.fullmatch(r"20\d\d", value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a year such as 2027")
    return int(value)


def build_parser():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ahead = sub.add_parser("next", help="the next scheduled issue")
    ahead.add_argument("--count", type=positive, default=1, help="how many coming issues to list (default 1)")
    ahead.set_defaults(handler=show_next)
    one = sub.add_parser("issue", help="one issue by its Journal number")
    one.add_argument("number", type=positive, help="Journal number, such as 1770")
    one.set_defaults(handler=show_issue)
    many = sub.add_parser("year", help="every issue with a publication date in one year")
    many.add_argument("year", type=year, help="for example 2027")
    many.set_defaults(handler=show_year)
    files = sub.add_parser("documents", help="recent general information PDFs")
    files.set_defaults(handler=show_documents)
    for command in (ahead, one, many, files):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv=None):
    return run(argv, build_parser, render, source_url=PAGE, publisher=OWNER, licence=TERMS)


if __name__ == "__main__":
    raise SystemExit(main())
