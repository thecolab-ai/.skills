#!/usr/bin/env python3
"""Look up the Commerce Commission's registers of Chorus non-retail users and telecommunications access code voters."""
from __future__ import annotations

import re
from datetime import date
from html import unescape
from typing import Any, Iterable
from urllib.parse import unquote, urljoin

from frame import Answer, Fail, Parser, get, has_words, run

from pdf_text import PdfError, read_pdf
from registers import MONTHS, iso, read_register

BASE = "https://www.comcom.govt.nz/regulated-industries/telecommunications/"
CHORUS, ELIGIBLE = BASE + "register-of-chorus-non-retail-users/", BASE + "register-of-eligible-persons/"
HOSTS = ("www.comcom.govt.nz",)
SOURCE = (CHORUS, "Commerce Commission", "CC BY 4.0")
FILE = re.compile(r'<a\s[^>]*?href="([^"]*/assets/[^"]+\.pdf)"', re.I | re.S)
NOT_LISTED = "Not being listed says nothing about whether a company is a genuine or licensed provider: this register has one narrow purpose."


def text_of(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def load(page_url: str, columns: str, word: str) -> tuple[dict, dict[str, Any]]:
    page = get(page_url, HOSTS)
    files = [f for f in FILE.findall(page.text) if word in f.casefold()]
    if not files:
        raise Fail(6, f"the register page no longer links its PDF: {page_url}")
    url = urljoin(page_url, unescape(files[0]))
    reply = get(url, HOSTS, timeout=40)
    if reply.body.lstrip()[:5] != b"%PDF-":
        raise Fail(6, f"the source did not send a PDF: {url}")
    try:
        register = read_register(read_pdf(reply.body), columns)
    except PdfError as exc:
        raise Fail(6, f"the register cannot be read ({exc}): open {url}") from exc
    if not register["entries"]:
        raise Fail(6, f"no entries were found in the register, so its layout has changed: open {url}")
    named = re.search(rf"((?:\d{{1,2}} )?(?:{MONTHS}) \d{{4}})(?:\D*)$", re.sub(r"[-_]+", " ", unquote(url.rsplit("/", 1)[1][:-4])), re.I)
    dates = {"newest_entry": max(e["date"] for e in register["entries"])}
    for key, text in (("header_last_updated", register["updated"]), ("file_name_date", named[1] if named else None)):
        try:
            dates[key] = iso(text) if text else None
        except ValueError:
            dates[key] = None
            register["problems"].append(f"invalid {key}: {text}")
    notes = []
    head = dates["header_last_updated"]
    if head and dates["newest_entry"][:len(head)] > head:
        notes.append(f"The register's heading says it was last updated {head}, but its newest entry is dated {dates['newest_entry']}. Give both.")
    if not head:
        notes.append("The register's own 'last updated' date was not found.")
    meta = {"source_url": url, "retrieved_at": reply.retrieved_at, "latest_data": max(d for d in dates.values() if d), "register_dates": dates,
            "register_page": page_url, "entries_in_register": len(register["entries"]), "partial": bool(register["problems"]),
            "skipped": len(register["problems"]), "skipped_reasons": register["problems"], "notes": notes}
    return register, meta


def finish(args: Any, rows: list[dict], meta: dict[str, Any]) -> Answer:
    if args.since:
        rows = [r for r in rows if r["date"] >= args.since]
    if args.name and not rows:
        meta["notes"] += [f"No entry matches '{args.name}'. Try one word of the name, or an earlier or legal name.", NOT_LISTED]
    meta["matched"] = len(rows)
    if len(rows) > args.limit:
        meta["notes"].append(f"Showing the first {args.limit} of {len(rows)}. Raise --limit for the rest.")
    return Answer(rows[:args.limit], meta)


def chorus(args: Any) -> Answer:
    register, meta = load(CHORUS, "User name", "chorus")
    rows = []
    for entry in register["entries"]:
        restricted = any("restricted to" in note.casefold() for note in entry["footnotes"])
        if not restricted and entry["missing_note"]:
            restricted = None
        rows.append({"register": "chorus-non-retail-users", "name": entry["name"], "date": entry["date"], "date_label": "added to register",
                     "restricted": restricted, "footnotes": entry["footnotes"], "page": entry["page"]})
    if args.name:
        rows = [r for r in rows if has_words(args.name, r["name"], *r["footnotes"])]
    if args.restricted:
        rows = [r for r in rows if r["restricted"]]
    meta["notes"].insert(0, "Users to whom Chorus may supply telecommunications services under section 69O of the Telecommunications Act 2001. It does not show what a user buys or whether it is still trading.")
    return finish(args, rows, meta)


def eligible(args: Any) -> Answer:
    register, meta = load(ELIGIBLE, "Company", "eligible")
    rows = []
    for entry in register["entries"]:
        status = entry["status"]
        kind = "blank" if not status else "renamed" if status.casefold().startswith("updated") else status.casefold() if status.casefold() in ("removed", "maintained") else "other"
        rows.append({"register": "eligible-persons", "name": entry["name"], "date": entry["date"], "date_label": "registered", "status": status,
                     "status_type": kind, "comment": entry["comment"], "footnotes": entry["footnotes"], "page": entry["page"]})
    if args.name:
        rows = [r for r in rows if has_words(args.name, r["name"], r["status"], r["comment"])]
    if args.status:
        rows = [r for r in rows if r["status_type"] == args.status]
    meta["notes"][:0] = ["Persons who may be able to vote on some draft telecommunications access codes. It is not a list of licensed or current providers, and no listing is needed to make a submission.",
                         "status is as published. A blank status is not explained in the register, so do not read it as removed or maintained."]
    return finish(args, rows, meta)


def applications(args: Any) -> Answer:
    page = get(CHORUS, HOSTS)
    part = page.text[page.text.find("Applications under consideration"):] if "Applications under consideration" in page.text else ""
    table = re.search(r"<table\b.*?</table>", part, re.S | re.I)
    lines = [[text_of(cell) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
             for row in re.findall(r"<tr\b.*?</tr>", table[0], re.S | re.I)] if table else []
    if not lines or [c.casefold() for c in lines[0]] != ["user's name", "date of application", "comments due", "decision due"]:
        raise Fail(6, "the 'Applications under consideration' table was not found, so its layout has changed")
    rows, odd = [], []
    for cells in lines[1:]:
        if not any(cells):
            continue
        if len(cells) != 4 or not cells[0]:
            odd.append(" | ".join(cells))
            continue
        rows.append({"name": cells[0], "date_of_application": cells[1] or None, "comments_due": cells[2] or None, "decision_due": cells[3] or None})
    notes = ["Applications to join the register of Chorus' non-retail users that the Commission is assessing. Dates are as published."]
    if not rows and not odd:
        notes.append("The page lists no applications under consideration at the moment.")
    return Answer(rows, {"source_url": CHORUS, "retrieved_at": page.retrieved_at, "latest_data": None, "partial": bool(odd), "skipped": len(odd),
                         "skipped_reasons": [f"could not read '{text[:80]}'" for text in odd], "notes": notes})


def show(answer: Answer) -> Iterable[str]:
    if "matched" in answer.meta:
        yield f"{answer.meta['matched']} of {answer.meta['entries_in_register']} entries"
    for row in answer.results:
        if "date_of_application" in row:
            yield f"{row['name']}: applied {row['date_of_application'] or 'date not given'}; comments due {row['comments_due'] or 'not given'}; decision due {row['decision_due'] or 'not given'}"
            continue
        extra = [row[key] for key in ("status", "comment") if row.get(key)] + row["footnotes"]
        if row.get("status_type") == "blank":
            extra.insert(0, "status blank")
        yield f"{row['name']}: {row['date_label']} {row['date']}" + (f". {'. '.join(extra)}" if extra else "")


def company_name(value: str) -> str:
    if not any(c.isalnum() for c in value):
        raise ValueError
    return value


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise ValueError
    return number


def day(value: str) -> str:
    return date.fromisoformat(value).isoformat()


def build_parser() -> Parser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("chorus", help="register of Chorus' non-retail users")
    one.add_argument("--restricted", action="store_true", help="only users limited to certain services")
    one.set_defaults(handler=chorus)
    two = commands.add_parser("access-codes", help="register of eligible persons for access codes")
    two.add_argument("--status", choices=["maintained", "removed", "renamed", "blank", "other"])
    two.set_defaults(handler=eligible)
    for command in (one, two):
        command.add_argument("--name", type=company_name, help="words from the company name. Earlier names in the notes are searched too")
        command.add_argument("--since", type=day, metavar="YYYY-MM-DD", help="added or registered on or after this date")
        command.add_argument("--limit", type=positive, default=300)
    commands.add_parser("applications", help="applications to join the Chorus register").set_defaults(handler=applications)
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build_parser(), lambda args: args.handler(args), show, SOURCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
