#!/usr/bin/env python3
"""How many aviation accidents and incidents TAIC is notified of each year, and how much it investigates."""
from __future__ import annotations

import html
import re
from datetime import date
from typing import Any
from urllib.parse import urljoin

import figures
import runner
from runner import InputError, Parser, Source, nzfetch, settle

ROOT = "https://taic.org.nz"
INDEX = ROOT + "/publications?field_publication_type=6"
LICENCE = "TAIC website CC BY 4.0 unless otherwise stated. Annual reports including 2025/26 state CC BY 3.0 NZ; not for use in legal proceedings (https://taic.org.nz/copyright)"
SCOPE = ("Notifications are the events regulators pass on to TAIC. The Civil Aviation Authority receives thousands of reports a year "
         "and passes on only those that meet set criteria, so this is not a count of all aviation incidents.")
FIRST = 2016  # the 2015/16 report gives its counts by mode only as a chart
NAMES = {"notifications_received": "notifications received", "active_domestic_inquiries": "active domestic inquiries",
         "reports_considered": "reports considered", "reports_published": "reports published", "inquiries_opened": "inquiries opened"}


def reports(src: Source) -> list[dict]:
    """Every annual report on the publications list, newest first."""
    found: dict[str, dict] = {}
    for page in range(10):
        text = src.text(INDEX + (f"&page={page}" if page else ""))
        total = re.search(r"results-count.*?<b>[\d\s-]+</b>\s*of\s*<b>(\d+)</b>", text, re.S)
        cards = re.findall(r'<h3 class="card__title">\s*<a href="(/publications/[^"]+)"[^>]*>(.*?)</a>', text, re.S)
        if page == 0 and total and int(total[1]) == 0 and not cards:
            return []
        if not total or not cards:
            raise ValueError("the list of annual reports is missing or has changed")
        for path, title in cards:
            years = re.search(r"(20\d\d)\D(20\d\d)$", html.unescape(title).strip())
            if not years or int(years[2]) != int(years[1]) + 1:
                raise ValueError(f"unexpected report title {title!r}")
            found[path] = {"year": f"{years[1]}/{years[2][2:]}", "period_end": f"{years[2]}-06-30", "url": ROOT + path, "counts_readable": int(years[1]) >= FIRST}
        if len(found) >= int(total[1]):
            return sorted(found.values(), key=lambda r: r["year"], reverse=True)
    raise ValueError("the list of annual reports did not end")


def load(src: Source, item: dict, mode: str) -> tuple[list[dict], list[str]]:
    text = src.text(item["url"])
    link = re.search(r'href="([^"]+\.pdf)"', text)
    if not link:
        raise ValueError("the report page has no PDF")
    pdf = urljoin(ROOT, html.unescape(link[1]))
    read = figures.read(src.bytes(pdf, max_bytes=20_000_000, timeout=30), item["year"])
    counts = read["counts"]
    warnings = [f"{item['year']}: {NAMES[k]} by mode add to {parts}, but the report's total is {counts['total'][k]}."
                for k in counts["total"] if (parts := sum(counts[m][k] for m in figures.MODES)) != counts["total"][k]]
    issued = re.search(r'Published on</span>\s*<time[^>]*datetime="(\d{4}-\d\d-\d\d)', text)
    published = issued[1] if issued and issued[1] > item["period_end"] else None  # some older pages give a date before the year ended
    if published:
        try:
            date.fromisoformat(published)
        except ValueError:
            published = None
    wanted = [*figures.MODES, "total"] if mode == "all" else [mode]
    return [{"year": item["year"], "period_end": item["period_end"], "mode": m, **counts[m], "published": published,
             "report_url": item["url"], "pdf_url": pdf, "pdf_pages": read["pages"]} for m in wanted], warnings


def financial_year(text: str) -> str:
    found = re.fullmatch(r"(20\d\d)[/-](?:20)?(\d\d)", text.strip())
    if not found or int(found[2]) != (int(found[1]) + 1) % 100:
        raise InputError(f"{text!r} is not a financial year: use 2025/26 for the year to 30 June 2026")
    return f"{found[1]}/{found[2]}"


def answer(args, src: Source) -> tuple[list[dict], dict]:
    start = financial_year(args.year) if getattr(args, "year", None) else None
    listed = reports(src)
    newest = listed[0]["period_end"] if listed else None
    if args.command == "reports":
        return listed, {**src.meta(INDEX, latest_data=newest), **settle(listed, []), "scope": SCOPE, "warnings": []}
    usable = [r for r in listed if r["counts_readable"]]
    if not listed:
        raise ValueError("no annual report is listed")
    if start:
        item = next((r for r in listed if r["year"] == start), None)
        if not item:
            raise InputError(f"no annual report for {start}. Reports run from {listed[-1]['year']} to {listed[0]['year']}")
        if item not in usable:
            raise InputError(f"the {start} report gives its counts by mode only as a chart: {item['url']}")
    chosen = [r for r in usable if r["year"] >= (start or "2021/22")] if args.command == "trend" else [r for r in usable if r["year"] == (start or usable[0]["year"])]
    if not chosen:
        raise ValueError("no annual report with counts is listed")
    rows, skipped, warnings, cause = [], [], [], None
    if args.command == "trend":
        for y in range(int((start or "2021/22")[:4]), int(chosen[0]["year"][:4])):
            year = f"{y}/{str(y + 1)[-2:]}"
            if not any(r["year"] == year for r in chosen):
                skipped.append(f"{year}: annual report missing from index")
    for item in chosen:
        try:
            got, notes = load(src, item, args.mode)
        except nzfetch.Blocked:
            raise
        except (nzfetch.FetchError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            cause = cause or exc
            skipped.append(f"{item['year']}: {exc}")
            continue
        rows += got
        warnings += notes
    state = settle(rows, skipped, cause)
    if args.command == "trend":
        warnings.append("What regulators pass on has changed over the years, so a rise or fall does not by itself show a change in safety.")
        if args.mode in ("maritime", "all"):
            warnings.append("Maritime NZ passed on far fewer notifications from late 2017 and far more in 2020/21. TAIC calls the years before and after not comparable.")
    today = runner.date.today()
    if args.command == "year" and not start and (today - date.fromisoformat(newest)).days > 600:
        warnings.append(f"The newest report listed is for {listed[0]['year']}. A later one is overdue.")
    meta = src.meta(chosen[0]["url"] if len(chosen) == 1 else INDEX, latest_data=rows[0]["period_end"])
    return rows, {**meta, **state, "units": "counts for the year to 30 June", "scope": SCOPE, "warnings": warnings}


def show(args, rows: list[dict], meta: dict[str, Any]) -> None:
    for row in rows:
        if args.command == "reports":
            print(f"{row['year']}  {'counts by mode' if row['counts_readable'] else 'chart only'}  {row['url']}")
        else:
            print(f"{row['year']} {row['mode']}: " + ", ".join(f"{row[k]:,} {name}" for k, name in NAMES.items() if k in row))
    print(f"Note: {SCOPE}")


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("year", help="one financial year (default newest)")
    one.add_argument("year", nargs="?", metavar="YYYY/YY", help="for example 2025/26, the year to 30 June 2026")
    many = sub.add_parser("trend", help="year by year")
    many.add_argument("--from", dest="year", metavar="YYYY/YY", help="first year, 2016/17 or later (default 2021/22)")
    listing = sub.add_parser("reports", help="the published annual reports")
    for command in (one, many):
        command.add_argument("--mode", choices=(*figures.MODES, "all"), default="aviation", help="all adds rail, maritime and the total")
    for command in (one, many, listing):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    source = Source(INDEX, "Transport Accident Investigation Commission", LICENCE, {"taic.org.nz"})
    return runner.run(build(), source, answer, show, argv)


if __name__ == "__main__":
    raise SystemExit(main())
