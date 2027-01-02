#!/usr/bin/env python3
"""Broadband speeds measured in New Zealand homes, from the Commerce Commission's Measuring Broadband New Zealand reports."""
from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any

import support
from pdftext import Pdf
from support import ArgumentParser, SkillError, changed, fetch_file, fold, plain, positive, run, some_of
from tables import read_table

PAGE = ("https://www.comcom.govt.nz/regulated-industries/telecommunications/monitoring-the-telecommunications-market/"
        "monitoring-new-zealands-broadband/reports-from-measuring-broadband-new-zealand/")
NAME = "nz-measured-broadband"
BLOCK = 1 << 18
MONTHS = {name: i for i, name in enumerate(calendar.month_name) if name}
TIMES = {"24/7": "all day", "Peak": "peak"}
PEAK = "Peak is 7pm to 11pm Monday to Friday, New Zealand time."


def reports() -> list[dict[str, Any]]:
    """Numbered reports on the index page, newest first."""
    page_html = support.fetch_page(PAGE, "Measuring Broadband")
    found = {}
    for href, label in re.findall(r'<a[^>]+href="([^"]+\.pdf)"[^>]*aria-label="Download ([^"]+)"', page_html):
        text = plain(label)
        match = re.search(r"\bReport (\d{2}) \W ([A-Z][a-z]+) (20\d\d)", text, re.I)
        if match and match[2] in MONTHS:
            url = support.links(f'href="{href}"', PAGE, ".")[0]
            found.setdefault(int(match[1]), {"report": int(match[1]), "published": f"{match[3]}-{MONTHS[match[2]]:02d}", "source_url": url})
    if not found:
        raise changed("the Commission's page lists no numbered Measuring Broadband New Zealand report")
    advertised = [int(n) for n in re.findall(r"\bReport\s+(\d{2})\b", plain(page_html) + " " + " ".join(re.findall(r'aria-label="Download ([^"]+)"', page_html)), re.I)]
    if advertised and max(advertised) > max(found):
        raise changed(f"the page mentions a newer report {max(advertised)} without a readable publication link")
    return [found[number] for number in sorted(found, reverse=True)]


def open_pdf(url: str) -> tuple[Pdf, list[str]]:
    """The reports are up to 70 MB, so only the blocks that hold the wanted pages are fetched."""
    times: list[str] = []
    blocks: dict[int, bytes] = {}

    def part(label: str, size: int) -> bytes:
        body, when = fetch_file(f"{url}#bytes={label}", NAME, lambda _address: support.fetch(url, timeout=120, headers={"Range": f"bytes={label}"}))
        if len(body) > size:
            raise changed("the source ignored a request for part of the report")
        times.append(when)
        return body

    def read(start: int, length: int) -> bytes:
        out = b""
        for index in range(start // BLOCK, (start + length - 1) // BLOCK + 1):
            if index not in blocks:
                blocks[index] = part(f"{index * BLOCK}-{(index + 1) * BLOCK - 1}", BLOCK)
            out += blocks[index]
            if len(blocks[index]) < BLOCK:
                break
        skip = start - start // BLOCK * BLOCK
        return out[skip:skip + length]

    return Pdf(read, part("-4096", 4096)), times


def period(pdf: Pdf) -> tuple[str | None, str | None]:
    """The dates that the opening page gives for the tests."""
    for index in range(min(3, pdf.count)):
        text = " ".join(run["text"] for run in pdf.layout(index)[0])
        match = re.search(r"collected between (\d+)\s*(?:st|nd|rd|th)?\s+([A-Z][a-z]+)(?: (20\d\d))? and (\d+)\s*(?:st|nd|rd|th)?\s+([A-Z][a-z]+)\s+(20\d\d)", text)
        if match and match[2] in MONTHS and match[5] in MONTHS:
            try:
                return (date(int(match[3] or match[6]), MONTHS[match[2]], int(match[1])).isoformat(), date(int(match[6]), MONTHS[match[5]], int(match[4])).isoformat())
            except ValueError:
                return None, None
    return None, None


def load(args: Any, table: str, skipped: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    listed = reports()
    chosen = next((r for r in listed if r["report"] == args.report), None) if args.report else listed[0]
    if chosen is None:
        raise SkillError(2, f"no report {args.report} on the Commission's page; it lists {listed[-1]['report']} to {listed[0]['report']}")
    pdf, times = open_pdf(chosen["source_url"])
    rows = read_table(pdf, table, skipped)
    start, end = period(pdf)
    warnings = []
    if end is None:
        warnings.append("The report's test dates could not be read; only its month of publication is given.")
    year, month = map(int, chosen["published"].split("-"))
    if chosen is listed[0] and (support.today() - date(year, month, 1)).days > 215:
        warnings.append(f"STALE: the newest report listed is from {chosen['published']}, though they come out every quarter.")
    meta = {"source_url": chosen["source_url"], "source_page": PAGE, "retrieved_at": min(times), "latest_data": end or chosen["published"], "report": chosen["report"],
            "published": chosen["published"], "tested_from": start, "tested_to": end}
    return rows, meta, warnings


def plan_names(query: str, names: set[str]) -> list[str]:
    """Starlink is the only satellite service in the tests; the report calls it LEO Satellite."""
    query = re.sub(r"^starlink\b", "LEO Satellite", query.strip(), flags=re.I)
    wanted = set(fold(query).split())
    found = sorted(name for name in names if wanted and wanted <= set(fold(name).split()))
    return found or some_of(query, names, "plan", every=True)


def answer(rows: list[dict[str, Any]], meta: dict[str, Any], warnings: list[str], skipped: list[str], limit: int | None, note: str, columns: tuple[str, ...]) -> support.Answer:
    if few := [r["provider"] for r in rows if "provider" in r and r["homes_tested"] < 30]:
        warnings.append(f"Fewer than 30 homes were tested for {', '.join(dict.fromkeys(few))}, so the average is rough.")
    shown, counts = support.page(rows, limit)
    meta.update(**counts, units="Mbps and milliseconds, averages over the homes tested", note=note)
    return shown, support.finish(meta, warnings, skipped), columns


def timed(rows: list[dict[str, Any]], skipped: list[str]) -> list[dict[str, Any]]:
    good = []
    for row in rows:
        if row["time"] and row["time"] not in TIMES:
            skipped.append(f"{row['plan']}: unknown time {row['time']!r}")
        else:
            good.append({**row, "time": TIMES.get(row["time"])})
    return good


def speeds(row: dict[str, Any]) -> dict[str, Any]:
    return {"time": row["time"], "homes_tested": row["units"], "download_mbps": row["download"], "upload_mbps": row["upload"], "latency_ms": row["latency"]}


def cmd_plans(args):
    skipped: list[str] = []
    rows, meta, warnings = load(args, "plans", skipped)
    rows = [{"plan": r["plan"], "area": r["area"], **speeds(r)} for r in timed(rows, skipped)]
    if args.plan:
        wanted = plan_names(args.plan, {r["plan"] for r in rows})
        rows = [r for r in rows if r["plan"] in wanted]
    if args.time:
        rows = [r for r in rows if r["time"] in (None, args.time)]
    if silent := [r["plan"] for r in rows if r["download_mbps"] is None]:
        warnings.append(f"The report gives no overall speed for {', '.join(dict.fromkeys(silent))}, only the number of homes.")
    if gaps := [f"{r['plan']} ({name.split('_')[0]})" for r in rows if r["download_mbps"] is not None for name in ("upload_mbps", "latency_ms") if r[name] is None]:
        warnings.append(f"The report leaves a figure blank for {', '.join(dict.fromkeys(gaps))}.")
    if few := [r["plan"] for r in rows if r["download_mbps"] is not None and r["homes_tested"] < 30]:
        warnings.append(f"Fewer than 30 homes were tested for {', '.join(dict.fromkeys(few))}, so the average is rough.")
    return answer(rows, meta, warnings, skipped, args.limit, f"{PEAK} Fibre areas have fibre in the street, non-fibre areas do not; 'All Areas' covers both.",
                  ("plan", "area", "time", "homes_tested", "download_mbps", "upload_mbps", "latency_ms"))


def cmd_providers(args):
    skipped: list[str] = []
    rows, meta, warnings = load(args, "providers", skipped)
    rows = [{"plan": r["plan"], "provider": r["provider"], **speeds(r)} for r in timed(rows, skipped)]
    if args.provider:
        wanted = some_of(re.sub(r"(?i)^(one ?nz|vodafone)$", "One New Zealand", args.provider.strip()), {r["provider"] for r in rows}, "provider with enough tests", every=True)
        rows = [r for r in rows if r["provider"] in wanted]
    if args.plan:
        wanted = plan_names(args.plan, {r["plan"] for r in rows})
        rows = [r for r in rows if r["plan"] in wanted]
    if args.time:
        rows = [r for r in rows if r["time"] in (None, args.time)]
    return answer(rows, meta, warnings, skipped, args.limit, f"{PEAK} Only providers with enough test homes on the plan are listed; grouped brands were tested together.",
                  ("plan", "provider", "time", "homes_tested", "download_mbps", "upload_mbps", "latency_ms"))


def cmd_video(args):
    skipped: list[str] = []
    rows, meta, warnings = load(args, "video", skipped)
    rows = [{"service": r["service"] + (f" ({r['tier'].lower()})" if r.get("tier") else ""), "provider": r["provider"], "homes_tested": r["units"], "latency_ms": r["latency"]} for r in rows]
    if args.service:
        wanted = some_of(args.service, {r["service"] for r in rows}, "video service", every=True)
        rows = [r for r in rows if r["service"] in wanted]
    if args.provider:
        wanted = some_of(re.sub(r"(?i)^(one ?nz|vodafone)$", "One New Zealand", args.provider.strip()), {r["provider"] for r in rows}, "provider with enough tests", every=True)
        rows = [r for r in rows if r["provider"] in wanted]
    return answer(rows, meta, warnings, skipped, args.limit, "Average time to reach the service's servers and back, fibre plans only. Lower is better.", ("service", "provider", "homes_tested", "latency_ms"))


def cmd_reports(args):
    rows = reports()
    shown, counts = support.page(rows, args.limit)
    return shown, {"source_url": PAGE, "retrieved_at": support.utc_now(), "latest_data": rows[0]["published"], **counts}, ("report", "published", "source_url")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, func, summary in (("plans", cmd_plans, "measured speed and latency by plan type"), ("providers", cmd_providers, "Fibre 500 and Fibre Max by provider"),
                                ("video", cmd_video, "latency to video call services by provider"), ("reports", cmd_reports, "the numbered reports")):
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        if name in ("plans", "providers"):
            command.add_argument("--plan", help="such as 'Fibre 500', Starlink, 4G or VDSL")
            command.add_argument("--time", choices=("peak", "all day"), help="only busy evening hours, or only the all-day average")
        if name in ("providers", "video"):
            command.add_argument("--provider", help="such as Spark, 'One NZ' or 2degrees")
        if name == "video":
            command.add_argument("--service", help="such as Zoom or Teams")
        if name != "reports":
            command.add_argument("--report", type=positive, help="report number (default: the newest)")
        command.add_argument("--limit", type=positive, help="most rows to return (default: all)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
