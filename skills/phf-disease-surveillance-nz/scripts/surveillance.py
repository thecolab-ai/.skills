#!/usr/bin/env python3
"""Read and validate PHF Science's notifiable-disease and wastewater CSV files."""
from __future__ import annotations

import csv
import io
import re
from datetime import date
from typing import Any

from support import SkillError, fetch

HOST = "raw.githubusercontent.com"
DISEASE_ROOT = "https://raw.githubusercontent.com/ESR-NZ/Notifiable-Diseases-Annual-Dashboard-/main/data/"
WASTEWATER_ROOT = "https://raw.githubusercontent.com/ESR-NZ/covid_in_wastewater/main/data/"
SUPPRESSED = "suppressed"
RATE = "Case rate per 100,000"
# --by value: (national file, the column that splits it)
SPLITS: dict[str | None, tuple[str, str | None]] = {
    None: ("National_Total.csv", None),
    "age": ("National_Age.csv", "Age Group (year)"),
    "sex": ("National_Sex.csv", "Sex Group"),
    "ethnicity": ("National_Ethnicity.csv", "Ethnic Group"),
    "district": ("DHB_Total.csv", "DHBName"),
}
NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def read_csv(url: str, header: list[str]) -> list[dict[str, str]]:
    text = fetch(url, HOST).decode("utf-8-sig", "replace")
    if "�" in text:
        raise SkillError(6, f"source file is not valid UTF-8: {url}")
    try:
        found, *lines = list(csv.reader(io.StringIO(text), strict=True)) or [[]]
    except csv.Error as exc:
        raise SkillError(6, f"source file is damaged: {exc} ({url})") from exc
    if found != header:
        raise SkillError(6, f"source file changed: columns are {found[:12]}, expected {header}")
    rows = []
    for number, cells in enumerate(lines, 2):
        if len(cells) != len(header):
            raise SkillError(6, f"source file is damaged near line {number}: {len(cells)} cells, expected {len(header)}")
        rows.append(dict(zip(header, cells)))
    if not rows:
        raise SkillError(6, f"source file has no rows: {url}")
    if not text.endswith("\n"):
        raise SkillError(6, f"source file looks cut off: {url}")
    return rows


def disease_file(by: str | None) -> str:
    return DISEASE_ROOT + SPLITS[by][0]


def read_diseases(by: str | None) -> list[dict[str, Any]]:
    """Rows as {disease, year, group, case_count, rate, rate_status}, all cells checked."""
    column = SPLITS[by][1]
    header = ["Disease", "Report Year", *([column] if column else []), "Case Count", RATE]
    rows: list[dict[str, Any]] = []
    seen = set()
    for raw in read_csv(disease_file(by), header):
        group = raw[column] if column else None
        key = (raw["Disease"], raw["Report Year"], group)
        if not raw["Disease"] or group == "" or not re.fullmatch(r"20[0-9]{2}", raw["Report Year"]):
            raise SkillError(6, f"source file changed: unexpected disease, year or group in {key}")
        if key in seen:
            raise SkillError(6, f"source file repeats a row: {key}")
        seen.add(key)
        if not re.fullmatch(r"[0-9]+", raw["Case Count"]):
            raise SkillError(6, f"source file changed: case count {raw['Case Count']!r} in {key}")
        if raw[RATE] == SUPPRESSED:
            rate, status = None, "suppressed by the source"
        elif NUMBER.fullmatch(raw[RATE]):
            rate, status = float(raw[RATE]), "published"
        else:
            raise SkillError(6, f"source file changed: rate {raw[RATE]!r} in {key}")
        rows.append(
            {
                "disease": raw["Disease"],
                "year": int(raw["Report Year"]),
                "group": group,
                "case_count": int(raw["Case Count"]),
                "rate": rate,
                "rate_status": status,
            }
        )
    return rows


def read_wastewater(regional: bool) -> tuple[str, list[dict[str, Any]]]:
    url = WASTEWATER_ROOT + ("ww_regional.csv" if regional else "ww_national.csv")
    level = "copies_per_day_per_person"
    header = (
        ["week_end_date", "Region", level, "population_covered", "n_sites"]
        if regional
        else ["week_end_date", "national_pop", level]
    )
    rows: list[dict[str, Any]] = []
    seen = set()
    for raw in read_csv(url, header):
        population = raw["population_covered" if regional else "national_pop"]
        area = raw["Region"] if regional else "New Zealand"
        try:
            week = date.fromisoformat(raw["week_end_date"])
        except ValueError as exc:
            raise SkillError(6, f"source file changed: week {raw['week_end_date']!r}") from exc
        if not area or (area, week) in seen or not NUMBER.fullmatch(population) or not NUMBER.fullmatch(raw[level]):
            raise SkillError(6, f"source file changed: missing, repeated or unreadable values for {area} {week}")
        sites = raw["n_sites"] if regional else ""
        if sites and not NUMBER.fullmatch(sites):
            raise SkillError(6, f"source file changed: number of sites {sites!r} for {area} {week}")
        seen.add((area, week))
        rows.append(
            {
                "area": area,
                "week_ending": week,
                "level": float(raw[level]),
                "population_covered": int(float(population)),
                "sites": int(float(sites)) if sites else None,
            }
        )
    return url, sorted(rows, key=lambda row: (row["area"], row["week_ending"]))
