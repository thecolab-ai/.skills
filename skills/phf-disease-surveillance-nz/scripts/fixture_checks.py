#!/usr/bin/env python3
"""Offline checks on trimmed PHF Science files."""
from __future__ import annotations

import contextlib
import io
import json
from datetime import date
from pathlib import Path
from typing import Any

import cli
import surveillance
from support import SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
TODAY = date(2026, 12, 22)


def ask(argv: list[str], changes: dict[str, Any] | None = None, today: date = TODAY) -> tuple[int, dict[str, Any]]:
    """Run the real CLI on fixture files; changes maps a file name to (old, new) text or an error."""
    changes = changes or {}

    def fake_fetch(url: str, host: str) -> bytes:
        name = url.rsplit("/", 1)[-1]
        text = (FIXTURES / name).read_text(encoding="utf-8")
        change = changes.get(name)
        if isinstance(change, SkillError):
            raise change
        if isinstance(change, str):
            text = change
        elif change:
            assert change[0] in text, change
            text = text.replace(*change, 1)
        return text.encode()

    saved = surveillance.fetch, cli.current_date
    surveillance.fetch, cli.current_date = fake_fetch, lambda: today
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--json"])
    finally:
        surveillance.fetch, cli.current_date = saved
    return code, json.loads(out.getvalue())


def fails(code: int, text: str, argv: list[str], changes: dict[str, Any] | None = None) -> None:
    got, payload = ask(argv, changes)
    assert got == code and payload["results"] == [], (got, payload)
    assert text in payload["error"]["message"], payload["error"]


def cases_and_rates() -> None:
    code, payload = ask(["cases", "whooping cough"])
    assert code == 0 and [(r["year"], r["case_count"], r["rate_per_100000"]) for r in payload["results"]] == [(2023, 141, 2.7), (2024, 1745, 33.0), (2025, 2678, 50.3)]
    assert payload["meta"]["latest_data"] == "2025" and "count" in payload["meta"]["units"] and "population" in payload["meta"]
    assert "warnings" not in payload["meta"]
    _, payload = ask(["cases", "measles", "--district", "northland"])
    assert [r["case_count"] for r in payload["results"]] == [0, 13] and "former" in payload["meta"]["district_basis"]
    _, payload = ask(["cases", "pertussis", "--by", "age"])
    assert [r["age"] for r in payload["results"]][:3] == ["0-4 years", "5-9 years", "10-14 years"] and len(payload["results"]) == 18


def suppressed_and_missing() -> None:
    _, payload = ask(["cases", "measles", "--by", "ethnicity"])
    pacific = next(r for r in payload["results"] if r["ethnicity"] == "Pacific")
    assert pacific["case_count"] == 1 and pacific["rate_per_100000"] is None and "suppressed" in pacific["rate_status"]
    _, payload = ask(["cases", "measles"], {"National_Total.csv": ("Measles,2024,1,suppressed\n", "")})
    assert any("PARTIAL" in w for w in payload["meta"]["warnings"]) and len(payload["results"]) == 2
    fails(6, "case count ''", ["cases", "measles"], {"National_Total.csv": ("Measles,2024,1,suppressed", "Measles,2024,,suppressed")})
    fails(6, "rate ''", ["cases", "measles"], {"National_Total.csv": ("Measles,2024,1,suppressed", "Measles,2024,1,")})


def changed_files_fail() -> None:
    fails(6, "columns are", ["cases", "measles"], {"National_Total.csv": ("Case Count", "Cases")})
    fails(6, "columns are", ["wastewater"], {"ww_national.csv": ("copies_per_day_per_person", "copies_per_person_per_day")})
    fails(6, "has no rows", ["cases", "measles"], {"National_Total.csv": 'Disease,Report Year,Case Count,"Case rate per 100,000"\n'})
    fails(6, "columns are", ["cases", "measles"], {"National_Total.csv": "<html>Not found</html>"})
    _, payload = ask(["wastewater", "--region", "waikato", "--weeks", "2"], {"ww_regional.csv": ("Waikato,758614,23000,1", "Waikato,758614,23000,")})
    assert payload["results"][-1]["sites"] is None and any("how many sites" in w for w in payload["meta"]["warnings"]), payload["meta"]
    fails(6, "number of sites", ["wastewater", "--region", "waikato"], {"ww_regional.csv": ("Waikato,758614,23000,1", "Waikato,758614,23000,n/a")})
    fails(6, "cut off", ["wastewater"], {"ww_national.csv": "week_end_date,national_pop,copies_per_day_per_person\n2026-12-13,2292000,58"})
    fails(6, "repeats", ["cases", "measles"], {"National_Total.csv": ("Measles,2024,1,suppressed\n", "Measles,2024,1,suppressed\n" * 2)})
    fails(4, "blocked", ["cases", "measles"], {"National_Total.csv": SkillError(4, "network error: blocked")})


def stale_data_is_flagged() -> None:
    _, payload = ask(["cases", "measles"], today=date(2028, 2, 1))
    assert payload["meta"]["warnings"][0].startswith("STALE")
    _, payload = ask(["wastewater", "--weeks", "3"])
    assert [r["week_ending"] for r in payload["results"]] == ["2026-11-29", "2026-12-06", "2026-12-13"] and "warnings" not in payload["meta"]
    _, payload = ask(["wastewater", "--weeks", "3"], today=date(2027, 2, 1))
    assert payload["meta"]["warnings"][0].startswith("STALE")
    _, payload = ask(["wastewater", "--region", "waikato", "--weeks", "2"])
    assert "Waikato stops at 2024-08-11" in payload["meta"]["warnings"][0] and payload["meta"]["latest_data"] == "2024-08-11"
    _, payload = ask(["wastewater", "--weeks", "3"], {"ww_national.csv": ("2026-12-06,2292000,3921433\n", "")})
    assert any("1 week(s) in this period" in w for w in payload["meta"]["warnings"])


def bad_input() -> None:
    fails(2, "matches more than one", ["cases", "hepatitis"])
    fails(2, "unknown disease", ["cases", "dragon pox"])
    fails(2, "wastewater command", ["cases", "covid-19"])
    fails(2, "years run from", ["cases", "measles", "--year", "2026"])
    fails(2, "unknown region", ["wastewater", "--region", "atlantis"])
    fails(2, "does not split", ["cases", "measles", "--district", "auckland", "--by", "age"])
    _, payload = ask(["cases", "pertussis", "--by", "age", "--limit", "2"])
    assert payload["meta"]["truncated"] and payload["meta"]["rows_matched"] == 18


CHECKS = (cases_and_rates, suppressed_and_missing, changed_files_fail, stale_data_is_flagged, bad_input)
