#!/usr/bin/env python3
"""What New Zealand agencies say they have done about TAIC's safety recommendations."""
from __future__ import annotations

import html
import re
from datetime import date, datetime
from typing import Any
from urllib.parse import urljoin

import report
import runner
from runner import InputError, Parser, Source, fold, nzfetch, settle

ROOT = "https://taic.org.nz"
INDEX = ROOT + "/publications?field_publication_type=383"
LICENCE = "CC BY 4.0 unless TAIC says otherwise; not for use in legal proceedings (https://taic.org.nz/copyright)"
SCOPE = ("Reported by the agencies themselves. TAIC collates the answers and does not check them. "
         "TAIC's recommendations are not mandatory.")
FIRST_YEAR = 2022  # earlier reports give totals and charts, not a status for each recommendation
AGENCIES = {"caa": "Civil Aviation Authority", "mnz": "Maritime NZ", "rail": "Rail sector", "ministry": "Ministry"}
STATUSES = {"implemented": r"(?<!being )\bimplemented\b", "being-implemented": r"\bbeing implemented\b", "accepted": r"\baccepted\b",
            "under-consideration": r"\bunder consideration\b", "rejected": r"\brejected\b", "no-further-action": r"\bno further action\b",
            "blank": r"^$"}


def reports(src: Source) -> list[dict]:
    """Every progress report on the publications list, newest first."""
    found: dict[str, dict] = {}
    for page in range(10):
        text = src.text(INDEX + (f"&page={page}" if page else ""))
        total = re.search(r'results-count.*?<b>[\d\s-]+</b>\s*of\s*<b>(\d+)</b>', text, re.S)
        cards = re.findall(r'<h3 class="card__title">\s*<a href="(/publications/[^"]+)"[^>]*>(.*?)</a>', text, re.S)
        if page == 0 and total and int(total[1]) == 0 and not cards:
            return []
        if not total or not cards:
            raise ValueError("the list of reports is missing or has changed")
        for path, title in cards:
            ended = re.search(r"(\d{1,2} (?:June|December) \d{4})$", " ".join(html.unescape(title).split()))
            if not ended:
                raise ValueError(f"unexpected report title {title!r}")
            day = datetime.strptime(ended[1], "%d %B %Y").date()
            found[path] = {"title": " ".join(html.unescape(title).split()), "period_end": day.isoformat(), "url": ROOT + path,
                           "status_per_recommendation": day.year >= FIRST_YEAR and day.month == 6}
        if len(found) >= int(total[1]):
            return sorted(found.values(), key=lambda r: r["period_end"], reverse=True)
    raise ValueError("the list of reports did not end")


def tidy(status: str | None) -> str | None:
    """The status as printed. A joint row holds one status for each recipient, so a repeat is shown as two."""
    twice = re.fullmatch(r"(.+) \1", status or "")
    return f"{twice[1]} / {twice[1]}" if twice else (status or None)


def load(src: Source, item: dict) -> tuple[list[dict], dict[str, Any]]:
    """Every recommendation in one report, and where its own totals disagree with its tables."""
    page = src.text(item["url"])
    link = re.search(r'href="([^"]+\.pdf)"', page)
    if not link:
        raise ValueError("the report page has no PDF")
    pdf = urljoin(ROOT, html.unescape(link[1]))
    read = report.read(src.bytes(pdf, max_bytes=20_000_000, timeout=30))
    end = date.fromisoformat(item["period_end"])
    if f"{end.day} {end:%B %Y}" not in read["title"]:
        raise ValueError(f"the PDF is not the report to {item['period_end']}")
    if any(not any(t["agency"].startswith(name) for t in read["tables"]) for name in AGENCIES.values()) or any(
            t["stated"] and not t["rows"] for t in read["tables"]):
        raise ValueError("a section of the report could not be read, so its layout has probably changed")
    rows, skipped, warnings = [], [], []
    for table in read["tables"]:
        where = f"{table['agency']}, {'newly issued' if table['kind'] == 'issued' else 'earlier'} recommendations, {item['period_end']}"
        skipped += [f"{where}, {text}" for text in table["unread"]]
        if table["stated"] is None:
            warnings.append(f"{where}: no total could be read to check the table against.")
        elif table["stated"] != len(table["rows"]):
            warnings.append(f"{where}: the report says {table['stated']} but its table lists {len(table['rows'])}.")
        for cells in table["rows"]:
            printed = re.match(report.NUMBER, cells["number"])[0]
            number = printed.zfill(6)
            try:
                issued = report.when(cells["issued"])
            except ValueError as exc:
                skipped.append(f"{where}, {number}: {exc}")
                continue
            texts = [n for n in read["notes"] if n["agency"] == table["agency"] and number in n["numbers"] and n["lines"]]
            text = "\n\n".join("\n".join(n["lines"]) for n in texts) or None
            said = re.match(rf"{report.NUMBER} \(([^)]+)\)", text or "")
            row = {"number": number, "inquiry": cells["inquiry"], "issued": issued, "agency": table["agency"], "recipient": cells["recipient"] or None,
                   "newly_issued": table["kind"] == "issued", "period_end": item["period_end"], "status": tidy(cells["status"]),
                   "previous_status": tidy(cells.get("status before")), "recommendation": cells.get("recommendation"),
                   "response": text, "pdf_page": cells["page"], "response_pdf_page": texts[0]["page"] if texts else None,
                   "report_url": item["url"], "pdf_url": pdf}
            if said and fold(said[1]) != fold(row["status"]):
                row["status_in_response"] = said[1]
            rows.append(row)
    return rows, {"skipped": skipped, "warnings": warnings}


def answer(args, src: Source) -> tuple[list[dict], dict]:
    listed = reports(src)
    if args.command == "reports":
        return listed, {**src.meta(INDEX, latest_data=listed[0]["period_end"] if listed else None), **settle(listed, []), "scope": SCOPE, "warnings": []}
    usable = [r for r in listed if r["status_per_recommendation"]]
    if not usable:
        raise ValueError("no report with a status for each recommendation is listed")
    wanted = None
    if args.command == "recommendation":
        found = re.fullmatch(r"(\d{3})\s*/?\s*(\d{2})", args.number.strip())
        if not found:
            raise InputError(f"{args.number!r} is not a recommendation number: use the form 029/23, with its leading zero")
        wanted, year = f"{found[1]}/{found[2]}", int(found[2])
        chosen = [r for r in usable if int(r["period_end"][:4]) >= (2000 if year < 70 else 1900) + year]
    else:
        chosen = [r for r in usable if r["period_end"].startswith(str(args.year))] if args.year else usable[:1]
        if not chosen:
            older = [r["url"] for r in listed if r["period_end"].startswith(str(args.year))]
            raise InputError(f"no {args.year} report gives a status for each recommendation. " + (f"Read {', '.join(older)}" if older else
                             f"Years with one: {', '.join(r['period_end'][:4] for r in usable)}"))
    rows, skipped, warnings, cause, done = [], [], [], None, []
    for item in chosen:
        try:
            got, notes = load(src, item)
        except nzfetch.Blocked:
            raise
        except (nzfetch.FetchError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            if len(chosen) == 1:
                raise
            cause = cause or exc
            skipped.append(f"report to {item['period_end']}: {exc}")
            continue
        rows += got
        done.append(item)
        skipped += notes["skipped"]
        warnings += notes["warnings"]
    if chosen and not done:
        raise cause or ValueError("no report could be read")
    if wanted:
        rows = [r for r in rows if r["number"] == wanted]
        if not rows:
            warnings.insert(0, f"{wanted} is not in the reports read. It may have gone to another body, been closed before July 2021, or not exist. "
                            "This does not show whether it was carried out.")
        elif done and rows[0]["period_end"] < done[0]["period_end"]:
            warnings.append(f"Among the entries read, {wanted} was last reported on {rows[0]['period_end']}.")
    else:
        rows = [r for r in rows if (not args.agency or r["agency"].startswith(AGENCIES[args.agency]))
                and (not args.status or re.search(STATUSES[args.status], fold(r["status"])))
                and (not args.recipient or fold(args.recipient) in fold(r["recipient"] or r["agency"]))
                and (not args.inquiry or fold(args.inquiry) == fold(r["inquiry"]))]
        if args.agency:  # leave out notes about sections nobody asked for
            warnings, skipped = ([w for w in group if w.startswith(AGENCIES[args.agency])] for group in (warnings, skipped))
    if any(r["status"] is None for r in rows):
        warnings.append("Where status is empty, the report leaves it blank.")
    if any("status_in_response" in r for r in rows):
        warnings.append("Where status_in_response is given, the report's table and its text disagree.")
    source = done[0] if len(done) == 1 else None
    meta = src.meta(source["url"] if source else INDEX, latest_data=done[0]["period_end"] if done else None)
    return rows, {**meta, "count": len(rows), "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped,
                  "reports_read": [r["period_end"] for r in done], "scope": SCOPE, "warnings": warnings}


def show(args, rows: list[dict], meta: dict) -> None:
    if args.command == "reports":
        for row in rows:
            print(f"{row['period_end']}  {'status for each recommendation' if row['status_per_recommendation'] else 'totals only'}  {row['url']}")
        return
    if not rows:
        print("No matching recommendations in the reports read.")
    for row in rows:
        print(f"{row['number']} ({row['inquiry']}), {row['recipient'] or row['agency']}, at {row['period_end']}: {row['status'] or 'status left blank'}"
              + (f" (previous report: {row['previous_status']})" if row["previous_status"] else ""))
        if row.get("status_in_response"):
            print(f"  The text gives the status as: {row['status_in_response']}")
        if args.command == "recommendation":
            for name in ("recommendation", "response"):
                if row[name]:
                    print(f"  {name.capitalize()}: {row[name]}")
            print(f"  {row['pdf_url']} page {row['pdf_page']}")
    print(f"Note: {SCOPE}")


def year(text: str) -> int:
    if not re.fullmatch(r"20\d\d", text):
        raise ValueError
    return int(text)


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    many = sub.add_parser("status", help="status of every recommendation in one yearly report")
    many.add_argument("--agency", choices=tuple(AGENCIES), help="section of the report. ministry is the transport ministry")
    many.add_argument("--recipient", metavar="NAME", help="for example KiwiRail or NZTA")
    many.add_argument("--status", choices=tuple(STATUSES))
    many.add_argument("--inquiry", metavar="NUMBER", help="for example RO-2023-104")
    many.add_argument("--year", type=year, metavar="YYYY", help=f"year to 30 June, {FIRST_YEAR} or later (default newest)")
    one = sub.add_parser("recommendation", help="one recommendation through every yearly report")
    one.add_argument("number", help="for example 029/23")
    listing = sub.add_parser("reports", help="the published reports")
    for command in (many, one, listing):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    source = Source(INDEX, "Transport Accident Investigation Commission", LICENCE, {"taic.org.nz"})
    return runner.run(build(), source, answer, show, argv)


if __name__ == "__main__":
    raise SystemExit(main())
