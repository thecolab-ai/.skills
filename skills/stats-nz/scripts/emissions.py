#!/usr/bin/env python3
"""Greenhouse gas emissions by region (year ended) and by industry (quarterly), from Stats NZ release files."""
from __future__ import annotations

import csv
import io
import re
from typing import Any

from polite import FILE_TTL, Fetched, SourceError, fetch
from provenance import provenance, result_envelope
from releases import range_note

HOST = "www.stats.govt.nz"
LICENCE = "CC BY 4.0 (https://www.stats.govt.nz/about-us/copyright/). Attribute Stats NZ."
DEFAULT_GAS = "Carbon dioxide equivalents"
UNITS = "Kilotonnes of carbon dioxide equivalents"
TOTALS_NOTE = (
    "Rows marked total or subtotal already contain their parts. Never add them to other rows. "
    "Tasman/Nelson already contains Tasman and Nelson."
)
BASIS_NOTE = (
    "Production-based accounts for New Zealand resident industries and households. "
    "They will not match the Ministry for the Environment's national greenhouse gas inventory."
)
# Labels that already contain other rows. A label in neither set is reported as unknown.
AGGREGATES = {
    "total", "total industry", "total all industries", "primary industries", "goods-producing industries", "service industries",
    "services excluding transport, postal, and warehousing", "agriculture, forestry, and fishing", "manufacturing and construction",
    "electricity, gas, water, and waste services", "transport, postal, and warehousing", "households",
}
PARTS = {
    "agriculture", "mining", "construction",
    "forestry and logging, fishing, and agricultural support services",
    "forestry, fishing, and support services to agriculture, forestry, and fishing",
    "wholesale and retail trade and accommodation and food services",
    "telecommunications, finance, rental, professional, administrative, arts and other services",
    "government and defence, education and health care",
    "wood and paper products manufacturing and printing", "non-metallic mineral and metallic product manufacturing",
    "food, beverage, and tobacco product manufacturing", "petroleum, chemical, polymer, and rubber product manufacturing",
    "other manufacturing nec", "electricity generation and gas supply", "water, sewerage, drainage, and waste services",
    "households (transport)", "households (heating/cooling)", "households (other)",
}
SOURCES = {
    "region": {
        "must": ["greenhouse gas emissions by region"],
        "columns": ["region", "anzsic_descriptor", "anzsic_descriptor2", "category", "gas", "units", "magnitude", "year", "data_val"],
    },
    "industry": {
        "must": ["greenhouse gas emissions (industry and household)", "quarter"],
        "columns": ["period", "anzsic", "anzsic_descriptor", "gas", "variable", "units", "data_value", "magnitude"],
    },
}


def pick_file(docs: list[dict[str, str]], by: str, newest_first: Any) -> dict[str, str]:
    found = [
        doc for doc in docs
        if doc["extension"] == "csv" and "intensity" not in doc["title"].lower()
        and all(word in doc["title"].lower() for word in SOURCES[by]["must"])
    ]
    if not found:
        raise SourceError(6, f"Stats NZ lists no emissions by {by} file; its title may have changed", f"https://{HOST}/large-datasets/csv-files-for-download/")
    return sorted(found, key=newest_first, reverse=True)[0]


def read_file(item: Fetched, by: str) -> list[dict[str, str]]:
    try:
        reader = csv.reader(io.StringIO(item.body.decode("utf-8-sig"), newline=""), strict=True)
        header = [name.strip().lower() for name in next(reader, [])]
        body = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise SourceError(6, f"emissions file could not be read: {exc}", item.final_url) from exc
    missing = [name for name in SOURCES[by]["columns"] if name not in header]
    if missing:
        raise SourceError(6, f"emissions file columns have changed: missing {', '.join(missing)}", item.final_url)
    if not body or any(len(row) != len(header) for row in body):
        raise SourceError(6, "emissions file is empty or has broken rows", item.final_url)
    return [dict(zip(header, row)) for row in body]


def row_type(industry: str, part: str, category: str, by: str) -> str:
    label = industry.lower()
    if part != "Total" or category != "Total":
        return "part"
    if label == "transport, postal, and warehousing" and by == "industry":  # only the regional file splits it further
        return "part"
    if label in AGGREGATES:
        return "total" if label.startswith("total") else "subtotal"
    if label == "manufacturing":  # only the quarterly file splits it further
        return "part" if by == "region" else "subtotal"
    return "part" if label in PARTS else "unknown"


def tidy(raw: dict[str, str], by: str, url: str) -> dict[str, Any]:
    text = raw["data_val" if by == "region" else "data_value"].strip().replace(",", "")
    if text and not re.fullmatch(r"-?\d+(\.\d+)?", text):
        raise SourceError(6, f"emissions file holds an unreadable value: {text!r}", url)
    if raw["units"].strip() != "Kilotonnes" or raw["magnitude"].strip() != "Carbon dioxide equivalents":
        raise SourceError(6, f"emissions units have changed: {raw['units']}, {raw['magnitude']}", url)
    row: dict[str, Any] = {}
    if by == "region":
        if not re.fullmatch(r"\d{4}", raw["year"]):
            raise SourceError(6, f"emissions file has an unreadable year: {raw['year']!r}", url)
        part, category = raw["anzsic_descriptor2"].strip(), raw["category"].strip()
        row.update({"region": raw["region"].strip(), "period": raw["year"], "period_type": "year ended"})
    else:
        if not re.fullmatch(r"\d{4}\.(03|06|09|12)", raw["period"]):
            raise SourceError(6, f"emissions file has an unreadable quarter: {raw['period']!r}", url)
        part = category = "Total"
        row.update({"period": raw["period"].replace(".", "-"), "period_type": "quarter ended"})
    industry = raw["anzsic_descriptor"].strip()
    row.update(
        {
            "industry": industry,
            "industry_part": part if part != "Total" else None,
            "household_use": category if category != "Total" else None,
            "gas": raw["gas"].strip(),
            "value": float(text) if text else None,
            "units": UNITS,
            "seasonal_adjustment": raw["variable"].strip() if by == "industry" else "Not applicable to annual data",
            "row_type": row_type(industry, part, category, by),
            "provisional": None,
            "status": "Not stated in the file",
        }
    )
    return row


def match_label(wanted: str, labels: set[str], what: str, url: str) -> str:
    want = wanted.strip().casefold()
    near = [label for label in labels if label.casefold() == want] or sorted(label for label in labels if want and want in label.casefold())
    if len(near) != 1:
        options = "; ".join(near or sorted(labels))
        raise SourceError(2, f"{wanted!r} matches {'several' if near else 'no'} {what} names. Choose from: {options}", url)
    return near[0]


def all_periods(found: set[str]) -> list[str]:
    """Every year or quarter from the first to the last, so one the whole file lacks is reported as missing."""
    first, last = min(found), max(found)
    if len(first) == 4:
        return [str(year) for year in range(int(first), int(last) + 1)]
    quarters = [f"{year}-{month}" for year in range(int(first[:4]), int(last[:4]) + 1) for month in ("03", "06", "09", "12")]
    return [q for q in quarters if first <= q <= last]


def query(
    docs: list[dict[str, str]],
    newest_first: Any,
    by: str,
    *,
    region: str | None = None,
    industry: str | None = None,
    gas: str = DEFAULT_GAS,
    adjustment: str = "both",
    parts: bool = False,
    start: str | None = None,
    end: str | None = None,
    last: int = 1,
) -> dict[str, Any]:
    doc = pick_file(docs, by, newest_first)
    item = fetch(doc["url"], ttl=FILE_TTL, allowed_hosts=frozenset({HOST}))
    rows = [tidy(raw, by, item.final_url) for raw in read_file(item, by)]
    chosen_gas = match_label(gas, {r["gas"] for r in rows}, "gas", item.final_url)
    wanted_industry = "Total"
    if industry and industry.strip().lower() != "all":
        wanted_industry = match_label(industry, {r["industry"] for r in rows}, "industry", item.final_url)
    elif industry:
        wanted_industry = ""
    picked = [r for r in rows if r["gas"] == chosen_gas and (not wanted_industry or r["industry"] == wanted_industry)]
    if not parts:
        picked = [r for r in picked if r["industry_part"] is None and r["household_use"] is None]
    if region:
        name = match_label(region, {r["region"] for r in rows}, "region", item.final_url)
        picked = [r for r in picked if r["region"] == name]
    if by == "industry" and adjustment != "both":
        label = {"actual": "Actual", "adjusted": "Seasonally adjusted"}[adjustment]
        picked = [r for r in picked if r["seasonal_adjustment"] == label]
    if not picked:
        raise SourceError(2, f"the file has no {chosen_gas} rows for that choice; it breaks down gases only for totals", item.final_url)

    every = all_periods({r["period"] for r in rows})
    for raw in (start, end):
        if raw and not re.fullmatch(r"\d{4}(-(0[1-9]|1[0-2]))?", raw):
            raise SourceError(2, f"date must be YYYY or YYYY-MM, got {raw!r}", item.final_url)
    width = len(every[-1])
    low, high = (start or "")[:width], (end + "-12" if end and len(end) == 4 else end or "9999-12")[:width]
    periods = [p for p in every if low <= p <= high]
    if not periods:
        raise SourceError(2, f"no periods in that range; the file covers {every[0]} to {every[-1]}", item.final_url)
    short = not (start or end) and last > len(periods)
    if not (start or end):
        periods = periods[-last:]

    def month(text: str, default: int) -> int:
        return int(text[:4]) * 12 + (int(text[5:7] or default) if width > 4 else 0)

    note = range_note(month(every[0], 12), month(every[-1], 12), 3 if width > 4 else 12,
                      month(start, 1) if start else None, month(end, 12) if end else None, f"{every[0]} to {every[-1]}")
    if short:
        note = f"The file has only {len(every)} of the {last} periods asked for: {every[0]} to {every[-1]}."
    keys = ("region", "industry", "industry_part", "household_use") + (("seasonal_adjustment",) if by == "industry" else ())
    kept = [r for r in picked if r["period"] in periods]
    have: dict[tuple, set[str]] = {}
    for r in picked:
        have.setdefault(tuple(r.get(k) for k in keys), set())
    for r in kept:
        series = have[tuple(r.get(k) for k in keys)]
        if r["period"] in series:
            raise SourceError(6, "emissions file repeats a row for the same period", item.final_url)
        if r["value"] is not None:
            series.add(r["period"])
    gaps = [
        {"series": ", ".join(str(k) for k in key if k), "missing_periods": [p for p in periods if p not in found]}
        for key, found in have.items() if len(found) < len(periods)
    ]
    kept.sort(key=lambda r: (r["period"], r["value"] if r["value"] is not None else -1), reverse=True)
    meta: dict[str, Any] = provenance(item.final_url, "Stats NZ", licence=LICENCE, latest_data=every[-1], retrieved_at=item.retrieved_at)
    meta.update(
        {
            "dataset": doc["title"], "units": UNITS, "period_type": rows[0]["period_type"],
            "complete": not gaps and not note, "missing": gaps, **({"range_note": note} if note else {}),
            "provisional_note": "The file does not say which figures are provisional. Stats NZ revises earlier periods with each release.",
            "totals_note": TOTALS_NOTE, "basis_note": BASIS_NOTE,
        }
    )
    return result_envelope(kept, meta)
