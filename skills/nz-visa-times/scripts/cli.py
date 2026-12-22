#!/usr/bin/env python3
"""Immigration New Zealand's published visa processing times."""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys
import unicodedata
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SKILL = "nz-visa-times"
PUBLISHER = "Immigration New Zealand"
LICENCE = "CC BY 3.0 NZ"
MONTHLY_URL = "https://www.immigration.govt.nz/about-us/research-and-statistics/visa-processing-times-by-month/"
WAIT_BASE = "https://www.immigration.govt.nz/process-to-apply/waiting-for-a-visa/processing-a-visa-application/how-long-it-takes-to-process-an-application/"
WAIT_PAGES = {
    "visitor": "visitor-visa-and-nzeta-wait-times/",
    "work": "work-visa-wait-times/",
    "employer": "employer-accreditation-job-check-and-aewv-wait-times/",
    "student": "student-visa-wait-times/",
    "resident": "resident-visa-wait-times/",
}
TIMEOUT = 25
STALE_MONTHS = 3
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
POINTS = ("p50", "p80", "p90")
HEADERS = ["median (50% of applications)", "80% of applications", "90% of applications"]
FIGURES = {
    "unit": "working days (weekends and public holidays are not counted)",
    "counts": "applications Immigration New Zealand decided in the period, not applications still waiting",
    "p50": "median: half of those applications were decided in this many working days or fewer",
    "p80": "80% of those applications were decided in this many working days or fewer",
    "p90": "90% of those applications were decided in this many working days or fewer",
}
NO_PUBLISH_DATE = "The page does not state the day it was published. Use the period shown with each figure."
WAITS_HINT = ". For NZeTA, job checks and employer accreditation, use the waits command."
ALIASES = {
    "aewv": "accredited employer work", "smc": "skilled migrant", "whv": "working holiday", "pte": "private training establishments",
    "uni": "universities", "university": "universities", "school": "schools", "polytechnic": "polytechnics",
    "spouse": "partner", "tourist": "visitor", "residence": "resident", "eta": "nzeta",
}
FILLER = {"visa", "visas", "a", "an", "the", "for", "of", "to", "and", "in", "application", "applications", "nz", "new", "zealand", "zealander"}


class SourceError(Exception):
    def __init__(self, code: int, message: str, *, url: str = MONTHLY_URL, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.url, self.retry_after = code, url, retry_after


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def nz_now() -> datetime:
    return datetime.now(ZoneInfo("Pacific/Auckland"))


def fetch_page(url: str) -> str:
    try:
        return nzfetch.fetch_text(url, timeout=TIMEOUT)
    except nzfetch.RateLimited as exc:
        raise SourceError(4, "Immigration New Zealand is rate-limiting requests; try again later", url=url, retry_after=exc.retry_after) from None
    except nzfetch.Blocked:
        raise SourceError(4, "Immigration New Zealand's site blocked this request", url=url) from None
    except nzfetch.FetchError as exc:
        raise SourceError(5, f"Immigration New Zealand's site is unavailable: {exc}", url=url) from None


def clean(markup: str) -> str:
    return re.sub(r"[\s​﻿]+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", markup))).strip()


def table_rows(table: str) -> list[list[str]]:
    rows = [[clean(c) for c in re.findall(r"(?s)<t[hd]\b[^>]*>(.*?)</t[hd]>", row)] for row in re.findall(r"(?s)<tr\b.*?</tr>", table)]
    return [row for row in rows if any(row)]


def words(value: str) -> list[str]:
    text = "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))
    result: list[str] = []
    for word in re.findall(r"[a-z0-9]+", text):
        result += ALIASES.get(word, word).split()
    return [w for w in result if w not in FILLER]


def matching(names: dict[str, str], query: str, hint: str = "") -> list[str]:
    """Exact name first; otherwise every name whose words (or group) hold them all. Unknown names are an error."""
    exact = [n for n in names if clean(n).lower() == clean(query).lower()]
    if exact:
        return exact
    wanted = set(words(query))
    found = [n for n, group in names.items() if wanted and wanted <= set(words(f"{n} {group}"))]
    if not found:
        raise InputError(f"no published visa type matches '{query}'. Published types: " + "; ".join(names) + hint)
    return found


# --- monthly page ----------------------------------------------------------


def figures(cells: list[str], where: str) -> dict[str, float | int]:
    values = {}
    for point, cell in zip(POINTS, cells, strict=True):
        if not re.fullmatch(r"\d+(?:\.\d+)?", cell):
            raise SourceError(6, f"the page shows '{cell or 'a blank'}' instead of a number of days for {where}")
        values[point] = float(cell) if "." in cell else int(cell)
    if not values["p50"] <= values["p80"] <= values["p90"]:
        raise SourceError(6, f"the 50%, 80% and 90% figures for {where} are out of order")
    return values


def parse_monthly(page: str) -> list[dict[str, Any]]:
    parts = re.split(r'(?s)<h2 class="block__title accordion-block__title">(.*?)</h2>', page)
    visas = []
    for group, body in zip(parts[1::2], parts[2::2]):
        for item in re.findall(r"(?s)<accordion-item\b.*?</accordion-item>", body):
            heading = re.search(r"(?s)<template v-slot:heading>(.*?)</template>", item)
            tables = re.findall(r"(?s)<table\b.*?</table>", item)
            if not tables:
                continue
            name = clean(heading.group(1)) if heading else ""
            if not name:
                raise SourceError(6, "a processing-time table has no visa name")
            visas.append(parse_visa(name, re.sub(r" processing times$", "", clean(group), flags=re.I), item, tables))
    if not visas:
        raise SourceError(6, "no processing-time tables were found; the page layout may have changed")
    names = [v["visa"] for v in visas]
    if len(set(names)) != len(names):
        raise SourceError(6, "the page lists the same visa type twice")
    return visas


def parse_visa(name: str, group: str, item: str, tables: list[str]) -> dict[str, Any]:
    if "work days" not in clean(item):
        raise SourceError(6, f"the page no longer says the figures for {name} are in work days")
    recent, months = None, []
    for table in tables:
        header, *body = table_rows(table)
        header = [h.lower() for h in header]
        caption = clean(match.group(1)) if (match := re.search(r"(?s)<caption\b[^>]*>(.*?)</caption>", table)) else ""
        if header == HEADERS and len(body) == 1 and len(body[0]) == 3 and recent is None:
            if "last 4 weeks" not in caption:
                raise SourceError(6, f"the latest table for {name} no longer says it covers the last 4 weeks")
            recent = {**figures(body[0], name), "source_caption": caption}
        elif len(header) == 4 and header[0].startswith("month") and header[1:] == HEADERS and not months:
            for row in body:
                match = re.fullmatch(r"([A-Za-z]+)\W+(\d{4})", row[0]) if len(row) == 4 else None
                if not match or match.group(1).lower() not in MONTHS:
                    raise SourceError(6, f"the monthly table for {name} has a row this skill cannot read")
                month = f"{match.group(2)}-{MONTHS.index(match.group(1).lower()) + 1:02}"
                months.append({"month": month, **figures(row[1:], f"{name}, {row[0]}")})
        else:
            raise SourceError(6, f"the table headings for {name} have changed")
    if recent is None or not months:
        raise SourceError(6, f"the page is missing a table for {name}")
    if len({m["month"] for m in months}) != len(months):
        raise SourceError(6, f"the monthly table for {name} repeats a month")
    return {"visa": name, "group": group, "last_4_weeks": recent, "months": sorted(months, key=lambda m: m["month"], reverse=True)}


def months_behind(month: str) -> int:
    now = nz_now()
    return (now.year - int(month[:4])) * 12 + now.month - int(month[5:])


def load_monthly() -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    visas = parse_monthly(fetch_page(MONTHLY_URL))
    latest = max(v["months"][0]["month"] for v in visas)
    warnings = []
    if months_behind(latest) < 0:
        raise SourceError(6, "the page lists a month that has not happened yet")
    if months_behind(latest) >= STALE_MONTHS:
        warnings.append(f"The newest month on the page is {latest}, so these figures look out of date.")
    return visas, provenance(MONTHLY_URL, PUBLISHER, licence=LICENCE, latest_data=latest), warnings


def dated(record: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    if record["months"][0]["month"] and months_behind(record["months"][0]["month"]) >= STALE_MONTHS and not warnings:
        warnings = [f"The newest month for this visa is {record['months'][0]['month']}, so its figures look out of date."]
    return {"date_published": None, "date_note": NO_PUBLISH_DATE, "figures": FIGURES, "warnings": warnings}


def cmd_list(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    visas, meta, _ = load_monthly()
    return [{"visa": v["visa"], "group": v["group"], "latest_month": v["months"][0]["month"]} for v in visas], meta


def cmd_times(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    visas, meta, warnings = load_monthly()
    names = matching({v["visa"]: v["group"] for v in visas}, " ".join(args.visa), WAITS_HINT)
    return [
        {"visa": v["visa"], "group": v["group"], "last_4_weeks": v["last_4_weeks"], "latest_month": v["months"][0], **dated(v, warnings)}
        for v in visas if v["visa"] in names
    ], meta


def cmd_trend(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    visas, meta, warnings = load_monthly()
    names = matching({v["visa"]: v["group"] for v in visas}, " ".join(args.visa), WAITS_HINT)
    results = []
    for v in visas:
        if v["visa"] not in names:
            continue
        new, old = v["months"][0], v["months"][-1]
        change = {"from": old["month"], "to": new["month"], **{p: round(new[p] - old[p], 1) for p in POINTS}}
        results.append({"visa": v["visa"], "group": v["group"], "months": v["months"], "change_in_working_days": change, **dated(v, warnings)})
    return results, meta


# --- weekly wait-time pages ------------------------------------------------


def parse_waits(page: str, url: str) -> list[dict[str, Any]]:
    text = clean(page)
    if "updated weekly" not in text or "50% of applications" not in text or "80% of applications" not in text:
        raise SourceError(6, "the wait-time page no longer explains its figures the same way", url=url)
    rows = []
    for table in re.findall(r"(?s)<table\b.*?</table>", page):
        found = table_rows(table)
        if not found or len(found[0]) != 3 or found[0][1].lower() != "average wait time":
            continue
        column = found[0][2]
        if column.lower() not in ("most completed within", "allow for"):
            raise SourceError(6, "the wait-time table headings have changed", url=url)
        for row in found[1:]:
            if len(row) != 3 or not all(row) or not all(re.fullmatch(r"\d+(?:\.\d+)? (?:hour|day|week|month)s?", cell) for cell in row[1:]):
                raise SourceError(6, "the wait-time table has a row this skill cannot read", url=url)
            weekly = column.lower() == "most completed within"
            rows.append({
                "type": row[0], "average_wait_time": row[1], column.lower().replace(" ", "_"): row[2],
                "period": "applications processed in the last 4 weeks" if weekly else "not stated by the source",
                "meaning": {
                    "average_wait_time": "how long it took for 50% of applications to be processed, in working time",
                    "most_completed_within": "based on 80% of applications processed, in working time",
                } if weekly else "The page does not define these two figures for this product.",
            })
    if not rows:
        raise SourceError(6, "no wait-time table was found; the page layout may have changed", url=url)
    return rows


def cmd_waits(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    url = WAIT_BASE + WAIT_PAGES[args.group]
    rows = parse_waits(fetch_page(url), url)
    if args.match:
        names = matching({r["type"]: "" for r in rows}, args.match)
        rows = [r for r in rows if r["type"] in names]
    note = "The page says it is updated weekly but does not state the day."
    return [{**r, "date_published": None, "date_note": note} for r in rows], provenance(url, PUBLISHER, licence=LICENCE)


def line(label: str, f: dict[str, Any]) -> str:
    return f"  {label}: 50% within {f['p50']}, 80% within {f['p80']}, 90% within {f['p90']} working days"


def print_human(command: str, results: list[dict[str, Any]], meta: dict[str, str]) -> None:
    for r in results:
        if command == "list":
            print(f"{r['group']}: {r['visa']}")
        elif command == "waits":
            most = r.get("most_completed_within")
            print(f"{r['type']}: average {r['average_wait_time']}; {'most completed within ' + most if most else 'allow for ' + r['allow_for']}")
        else:
            print(f"{r['visa']} ({r['group']})")
            if command == "times":
                print(line("Last 4 weeks", r["last_4_weeks"]))
                print(line(r["latest_month"]["month"], r["latest_month"]))
            else:
                for month in r["months"]:
                    print(line(month["month"], month))
                c = r["change_in_working_days"]
                print(f"  Change {c['from']} to {c['to']}: 50% {c['p50']:+g}, 80% {c['p80']:+g}, 90% {c['p90']:+g} working days")
            for warning in r["warnings"]:
                print(f"  Warning: {warning}")
    if command in ("times", "trend"):
        print(f"Figures cover {FIGURES['counts']}. {NO_PUBLISH_DATE}")
    elif command == "waits":
        print("Average = 50% of applications processed in the last 4 weeks; most completed = 80%. Working time. NZeTA figures are not defined by the page.")
    print(f"Source: {meta['publisher']} {meta['source_url']} ({LICENCE}; retrieved {meta['retrieved_at']})")


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Immigration New Zealand's published visa processing times")
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list", help="list visa types with monthly figures")
    times = sub.add_parser("times", help="latest processing times for a visa type")
    trend = sub.add_parser("trend", help="last 6 months for a visa type")
    for command in (times, trend):
        command.add_argument("visa", nargs="+", help="visa name or words from it, e.g. partner visitor")
    waits = sub.add_parser("waits", help="rounded weekly wait times, including NZeTA and job checks")
    waits.add_argument("group", choices=sorted(WAIT_PAGES), help="wait-time page")
    waits.add_argument("--match", help="only types holding these words, e.g. nzeta")
    for command in (listing, times, trend, waits):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    meta, retry = provenance(MONTHLY_URL, PUBLISHER, licence=LICENCE), None
    try:
        args = build_parser().parse_args(argv)
        results, meta = {"list": cmd_list, "times": cmd_times, "trend": cmd_trend, "waits": cmd_waits}[args.command](args)
        if args.json:
            print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        else:
            print_human(args.command, results, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except SourceError as exc:
        code, message, retry = exc.code, str(exc), exc.retry_after
        meta = provenance(exc.url, PUBLISHER, licence=LICENCE)
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry), indent=2, ensure_ascii=False))
    else:
        print(f"{SKILL}: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
