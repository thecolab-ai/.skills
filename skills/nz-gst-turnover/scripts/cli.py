#!/usr/bin/env python3
"""GST filers and net GST by turnover band in New Zealand, from Inland Revenue's yearly statistics."""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime, timezone
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, run, same, show, tidy

PUBLISHER = "Inland Revenue"
LICENCE = "CC BY 4.0"
PAGE = "https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/net-inland-revenue-gst-statistics/net-inland-revenue-gst-statistics-datasets"
FILE = ("https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/tax-statistics---current/revenue-and-refunds/"
        "net-ird-gst-statistics/net-ird-gst-statistics/net-ird-gst-statistics-2026.xlsx")
MILLION = "NZD million"
BLOCKS = {"filers": ("number of gst filers by turnover band", "GST filers", "filers"), "gst": ("net inland revenue gst by turnover band", "Net GST", MILLION)}


def read() -> tuple[dict[int, dict[str, Any]], dict[str, Any], list[str]]:
    url, _, warnings = tablekit.linked_file(PAGE, r"/-/media/.*gst-statistics.*\.xlsx(\?|$)", FILE)
    rows = tablekit.Workbook(tablekit.fetch(url)).sheet(r"table.*gst statistics")
    stamp = re.search(r"modified=(\d{14})", url)
    try:
        changed = datetime.strptime(stamp[1], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc) if stamp else None
    except ValueError:
        changed = None
    return rows, {"download_url": url, "file_confirmed": not warnings,
                  "released": changed.astimezone(tablekit.nztime.NZ).date().isoformat() if changed else None}, warnings


def revisions(marks: dict[int, str], chosen: list[int]) -> list[str]:
    """Which of the years in the answer the source marks as revised or new."""
    changed = [str(year) for year in chosen if marks.get(year) == "r"]
    new = [str(year) for year in chosen if marks.get(year) == "new"]
    return ([f"Revised in this release: {', '.join(changed)}."] if changed else []) + ([f"New in this release: {', '.join(new)}."] if new else [])


def value_and_note(got: tuple[Any, str | None], unit: str) -> dict[str, Any]:
    value = got[0] if got[0] is None else tidy(round(got[0], 2))
    return {"value": value, "unit": unit, **({"note": got[1]} if got[1] else {})}


def words(r: dict[str, Any]) -> str:
    if r["value"] is None:
        return "not published"
    if r["unit"] == MILLION:
        return f"{'-' if r['value'] < 0 else ''}${show(abs(r['value']))} million"
    return f"{show(r['value'])} {r['unit']}"


def band_facts(label: Any) -> dict[str, Any]:
    """The source's band as words and limits in dollars. The first band is the bare number 0."""
    if label in (0.0, "0"):
        return {"turnover_band": "No turnover", "from_dollars": 0, "to_dollars": 0}
    limits = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", str(label))]
    text = same(str(label))
    if text == "total":
        return {"turnover_band": "Total"}
    if len(limits) == 2 and limits[0] < limits[1]:
        return {"turnover_band": str(label).strip(), "from_dollars": limits[0], "to_dollars": limits[1]}
    if len(limits) == 1 and text.startswith("greater than"):
        return {"turnover_band": str(label).strip(), "over_dollars": limits[0]}
    raise Failure(6, f"source schema changed: {label!r} is not a turnover band")


def choose_band(bands: list[dict[str, Any]], asked: str) -> str:
    text = asked.strip().lower()
    if text in ("total", "all"):
        return "Total"
    if text in ("0", "zero", "none", "no turnover", "$0"):
        return "No turnover"
    limits = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", text)]
    over = re.match(r"(over|more than|above|greater than)\b", text)
    plain = re.fullmatch(r"(over|more than|above|greater than)?[\s$]*\d[\d,]*(\s*(to|-|–)[\s$]*\d[\d,]*)?", text)
    for band in bands:
        if plain and limits and limits == ([band.get("over_dollars")] if over else [band.get("from_dollars"), band.get("to_dollars")]):
            return band["turnover_band"]
    raise Failure(2, f"unknown turnover band {asked!r}; the source has: {'; '.join(b['turnover_band'] for b in bands)}")


def by_band(args: argparse.Namespace) -> Answer:
    rows, facts, warnings = read()
    title, measure, unit = BLOCKS[args.command]
    start = next((n for n in sorted(rows) if same(str(rows[n].get("A", ""))).startswith(title)), None)
    head = next((n for n in sorted(rows) if start and n > start and "A" in rows[n]), None)
    if head is None or same(str(rows[head]["A"])) != "turnover band":
        raise Failure(6, f"source schema changed: no table of {title}")
    if unit == MILLION and not re.search(r"\(\$M\)", rows[start]["A"], re.I):
        raise Failure(6, "source schema changed: expected net GST in millions of dollars")
    days = {col: day for col, value in in_order(rows[head]) if col != "A" and (day := tablekit.excel_date(value))}
    if (len(days) < 2 or len(days) != len(rows[head]) - 1
            or any(day.month != 3 for day in days.values())
            or len({day.year for day in days.values()}) != len(days)):
        raise Failure(6, "source schema changed: the header does not hold one March date per year")
    years = {col: day.year for col, day in days.items()}
    marks = {years[col]: str(v).strip().lower() for n in rows if start < n < head for col, v in rows[n].items() if col in years}
    body = []
    for n in sorted(n for n in rows if n > head):
        if "A" not in rows[n]:
            break
        body.append((band_facts(rows[n]["A"]), rows[n]))
        if body[-1][0]["turnover_band"] == "Total":
            break
    if len(body) < 3 or body[-1][0]["turnover_band"] != "Total":
        raise Failure(6, "source schema changed: the bands do not end in a total")
    if body[0][0]["turnover_band"] != "No turnover":
        raise Failure(6, "source schema changed: missing zero turnover band")
    if any(set(row) - {"A"} - days.keys() for _, row in body):
        raise Failure(6, "source schema changed: turnover data without a year")
    wanted = choose_band([band for band, _ in body], args.band) if args.band is not None else None
    chosen, reader, records = choose_years(args, list(years.values())), Reader(), []
    for col, year in years.items():
        if year not in chosen:
            continue
        cells = [row.get(col) for _, row in body]
        if all(isinstance(v, float) for v in cells) and abs(sum(cells[:-1]) - cells[-1]) > 1:
            raise Failure(6, f"source schema changed: the bands do not add up to the total for {year}")
        for band, row in body:
            if wanted in (None, band["turnover_band"]):
                got = reader.number(f"{band['turnover_band']}, {year}", row.get(col))
                if got is not None:
                    records.append({"year_ended_march": year, **band, "measure": measure, **value_and_note(got, unit)})
    end = date(max(years.values()), 3, 31)
    notes = ["Turnover is gross sales including GST."]
    if args.command == "gst":
        notes += ["GST that Customs collects on imports is not included.", "A negative amount means the band was paid back more than it paid."]
    return Answer(records, lambda r: f"{r['year_ended_march']}  {r['turnover_band']}: {words(r)}", source_url=PAGE, publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"year ended {tablekit.long_date(end)}",
                  warnings=warnings + tablekit.overdue(end, 545, "www.ird.govt.nz/about-us/tax-statistics"),
                  skipped=reader.skipped, notes=notes + revisions(marks, chosen), **facts)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("filers", "number of GST filers"), ("gst", "net GST, in millions of dollars")):
        command = sub.add_parser(name, help=text)
        command.add_argument("--band", help="a band by its limits ('1 to 60000', 'over 100000000'), or zero or total; default: every band")
        add_years(command, "year ended March")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, by_band, PAGE, PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
