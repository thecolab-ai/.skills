#!/usr/bin/env python3
"""Published ratios and totals for New Zealand industries, from the Stats NZ business performance benchmarker."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from statsnz import (
    ArgumentParser, Page, SourceError, cell, choose, cut, decode, fold, load_file, load_page, meta_for, number, positive, read_csv, result_envelope, run,
)

PAGE_URL = "https://www.stats.govt.nz/experimental/business-performance-benchmarker/"
SIZES = ["micro", "small", "medium", "large"]
RATIO_COLUMNS = ["Industry_Division", "Industry_ANZSIC_class_name", "Ratio", "Industry_ANZSIC_class_code", "Value_min_range",
                 "Value_max_range", "Value_median", "Sizeband_name", "Sizeband_min", "Sizeband_max"]
TOTAL_COLUMNS = ["Industry_Division", "Industry_Class", "Industry_ANZSIC_class_code", "Variable", "Accuracy_category"]
MARKERS = {"n/a": "not available", "C": "confidential", "S": "suppressed", "": "blank"}
RATIO_NOTE = "Ratios come from Inland Revenue tax data for the financial year. A business can work in more than one industry, so Stats NZ says to use them with caution."
TOTAL_NOTE = ("Dollar totals sit below the design level of the main Annual enterprise survey and skip its usual quality checks. "
              "Business and employee counts are February snapshots, and the accuracy text does not cover them.")
MAX_INDUSTRIES = 10


def value(raw: str, odd: list[str]) -> float | int | None:
    got = number(raw)
    if got is None and raw not in MARKERS:
        odd.append(raw)
    return got


def load(kind: str, page: Page, skipped: list[str]) -> tuple[list[dict[str, str]], str, str, str]:
    """Rows, file URL, financial year and retrieval time for 'ratios' or 'totals'."""
    title, url = page.document(r"benchmark ratios" if kind == "ratios" else r"financial data")
    year = re.search(r"\b(20\d\d)\b", title)
    if not year:
        raise SourceError(6, f"Stats NZ file title no longer states a year: {title}", PAGE_URL)
    item = load_file(url)
    rows = read_csv(decode(item, url), url, RATIO_COLUMNS if kind == "ratios" else TOTAL_COLUMNS, skipped)
    return rows, url, year.group(1), item.retrieved_at


def pick_industries(wanted: str, names: dict[str, str]) -> list[str]:
    """Codes for a code or a name; empty when nothing matches. names maps code to published name."""
    code = wanted.strip().upper()
    if re.fullmatch(r"[A-Z]\d{2,6}", code):
        return [code] if code in names else []
    try:
        chosen = set(choose(wanted, names.values(), "industry", PAGE_URL))
    except SourceError:
        return []
    found = [c for c, n in names.items() if n in chosen]
    if len(found) > MAX_INDUSTRIES:
        some = "; ".join(f"{c} {names[c]}" for c in found[:MAX_INDUSTRIES])
        raise SourceError(2, f"{wanted!r} matches {len(found)} industries, for example {some}. Use a code", PAGE_URL)
    return found


def no_industry(wanted: str) -> SourceError:
    return SourceError(2, f"no industry matches {wanted!r}. Search with: industries --words WORD", PAGE_URL)


def names_of(rows: list[dict[str, str]], column: str) -> dict[str, str]:
    return {r["Industry_ANZSIC_class_code"]: r[column] for r in rows}


def finish(page: Page, url: str, year: str, retrieved: str, note: str, odd: list[str], skipped: list[str], **extra: Any) -> dict[str, Any]:
    warnings = [f"{len(odd)} values are neither a number nor a known marker and are null: {', '.join(sorted(set(odd))[:5])}"] if odd else []
    return meta_for(url, retrieved, f"{year} financial year", page=page, skipped=skipped, warnings=warnings, notes=[note], **extra)


def industries(args: argparse.Namespace) -> dict[str, Any]:
    page = load_page(PAGE_URL)
    skipped: list[str] = []
    totals, url, year, retrieved = load("totals", page, skipped)
    ratios, ratio_url, _, _ = load("ratios", page, skipped)
    with_ratios = set(names_of(ratios, "Industry_ANZSIC_class_name"))
    words = fold(args.words or "").split()
    seen, rows = set(), []
    for row in totals:
        code = row["Industry_ANZSIC_class_code"]
        haystack = " " + fold(f"{row['Industry_Class']} {row['Industry_Division']} {code}")
        if code in seen or not all(f" {w}" in haystack for w in words):
            continue
        seen.add(code)
        rows.append({"industry_code": code, "industry": row["Industry_Class"], "division": row["Industry_Division"], "has_ratios": code in with_ratios})
    shown, counts = cut(sorted(rows, key=lambda r: r["industry_code"]), args.limit)
    return result_envelope(shown, finish(page, url, year, retrieved, TOTAL_NOTE, [], skipped, ratios_url=ratio_url, **counts))


def ratios(args: argparse.Namespace) -> dict[str, Any]:
    page = load_page(PAGE_URL)
    skipped: list[str] = []
    rows, url, year, retrieved = load("ratios", page, skipped)
    names = names_of(rows, "Industry_ANZSIC_class_name")
    codes = pick_industries(args.industry, names)
    if not codes:
        totals, total_url, *_ = load("totals", page, skipped)
        all_names = names_of(totals, "Industry_Class")
        only = pick_industries(args.industry, all_names)
        if not only:
            raise no_industry(args.industry)
        label = "; ".join(f"{c} {all_names[c]}" for c in only)
        raise SourceError(2, f"Stats NZ publishes no ratios for {label}. Totals are available with: financials --industry {only[0]}", total_url)
    wanted = set(choose(args.ratio, [r["Ratio"] for r in rows], "ratio", url)) if args.ratio else None
    odd: list[str] = []
    out = []
    for row in rows:
        if row["Industry_ANZSIC_class_code"] not in codes or (wanted and row["Ratio"] not in wanted):
            continue
        if args.size and row["Sizeband_name"].lower() != args.size:
            continue
        low, middle, high = (value(row[c], odd) for c in ("Value_min_range", "Value_median", "Value_max_range"))
        out.append({
            "industry_code": row["Industry_ANZSIC_class_code"], "industry": row["Industry_ANZSIC_class_name"], "year": int(year),
            "size": row["Sizeband_name"], "turnover_band_nzd": {"min": value(row["Sizeband_min"], odd), "max": value(row["Sizeband_max"], odd)},
            "ratio": row["Ratio"], "unit": "times per year" if "per annum" in row["Ratio"].lower() else "ratio",
            "low": low, "median": middle, "high": high,
            "published": {"low": row["Value_min_range"], "median": row["Value_median"], "high": row["Value_max_range"]},
        })
    order = {s: i for i, s in enumerate(SIZES)}
    out.sort(key=lambda r: (r["industry_code"], r["ratio"], order.get(r["size"].lower(), 9)))
    if not out:
        raise SourceError(6, f"no rows for {names[codes[0]]} at the requested size, though the file lists the industry; its layout has changed", url)
    return result_envelope(out, finish(page, url, year, retrieved, RATIO_NOTE, odd, skipped, complete=True))


def financials(args: argparse.Namespace) -> dict[str, Any]:
    page = load_page(PAGE_URL)
    skipped: list[str] = []
    rows, url, year, retrieved = load("totals", page, skipped)
    years = {int(c[6:]): c for c in rows[0] if re.fullmatch(r"Total_20\d\d", c)}
    if not years:
        raise SourceError(6, "Stats NZ totals file has no Total_YYYY columns; its layout has changed", url)
    if args.year and args.year not in years:
        raise SourceError(2, f"year must be one of {', '.join(map(str, sorted(years)))}", url)
    codes = pick_industries(args.industry, names_of(rows, "Industry_Class"))
    if not codes:
        raise no_industry(args.industry)
    wanted = set(choose(args.variable, [r["Variable"] for r in rows], "variable", url)) if args.variable else None
    odd: list[str] = []
    out = []
    for row in rows:
        if row["Industry_ANZSIC_class_code"] not in codes or (wanted and row["Variable"] not in wanted):
            continue
        money = row["Variable"].endswith("($m)")
        for when, column in sorted(years.items()):
            if args.year in (None, when):
                out.append({
                    "industry_code": row["Industry_ANZSIC_class_code"], "industry": row["Industry_Class"], "year": when,
                    "variable": row["Variable"].removesuffix("($m)").strip(), "value": value(row[column], odd),
                    "unit": "NZD million" if money else "count at February", "published": row[column],
                    "accuracy": row["Accuracy_category"] or None,
                })
    return result_envelope(out, finish(page, url, year, retrieved, TOTAL_NOTE, odd, skipped, complete=True))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    last = None
    for row in payload["results"]:
        heading = f"{row['industry_code']} {row['industry']}"
        if args.command == "industries":
            yield f"{heading} | {row['division']} | {'ratios and totals' if row['has_ratios'] else 'totals only'}"
            continue
        if heading != last:
            yield heading
            last = heading
        raw = row["published"]
        if args.command == "ratios":
            band = row["turnover_band_nzd"]
            yield (f"  {row['ratio']} ({row['unit']}), {row['size']} turnover ${cell(band['min'])} to ${cell(band['max'])}: "
                   f"median {cell(row['median'], raw['median'])}, low {cell(row['low'], raw['low'])}, high {cell(row['high'], raw['high'])}")
        else:
            reason = MARKERS.get(raw)
            yield f"  {row['year']} {row['variable']}: {cell(row['value'], f'{raw} ({reason})' if reason else raw)} {row['unit']}" + (f" | {row['accuracy']}" if row["accuracy"] else "")


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("industries", help="find industry codes and see which have ratios")
    find.add_argument("--words", help="words in the industry or division name")
    find.add_argument("--limit", type=positive, default=50)
    find.set_defaults(run=industries)
    ratio = sub.add_parser("ratios", help="benchmark ratios by turnover band")
    ratio.add_argument("--industry", required=True, help="code such as H451100, or words from the name")
    ratio.add_argument("--size", choices=SIZES)
    ratio.add_argument("--ratio", help="words from the ratio name, such as 'gross profit' or wages")
    ratio.set_defaults(run=ratios)
    total = sub.add_parser("financials", help="industry income, spending, profit, assets and counts")
    total.add_argument("--industry", required=True, help="code such as H451100, or words from the name")
    total.add_argument("--year", type=positive)
    total.add_argument("--variable", help="income, expenditure, profit, assets, business count or employee count")
    total.set_defaults(run=financials)
    for command in (find, ratio, total):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, PAGE_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
