#!/usr/bin/env python3
"""Offline checks on rows copied from EECA's published CSV."""
import sys
from pathlib import Path

import base
import cli
from offline import ask, code, failures, fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

CSV = fixture("eeud.csv")
PAGES = {"energy-end-use-database": fixture("landing.html"), "EEUD-Data": CSV}


def altered(old, new, count=1):
    assert old.encode() in CSV, old
    return {**PAGES, "EEUD-Data": CSV.replace(old.encode(), new.encode(), count)}


def fixtures():
    heat = ask(PAGES, "use", "--sector", "residential", "--technology", "heat pump (for heating)")
    assert [r["energy_tj"] for r in heat["results"]] == [4671.165808]
    assert heat["meta"]["latest_data"] == "2024-12-31" and heat["meta"]["edition"] == "1.5" and heat["meta"]["released"] == "2026-06-18"
    assert heat["meta"]["source_url"].endswith("EEUD-Data-2017-2024.csv") and "TJ" in heat["meta"]["unit"]
    cars = ask(PAGES, "electric-vehicles")
    by_class = {(r["technology_group"], r["technology"]): r["energy_tj"] for r in cars["results"]}
    assert by_class["Bus", "Battery Electric Vehicle"] == 47.78543319 and len(by_class) == 9
    assert cars["meta"]["totals_by_year"] == [{"year": 2024, "sum_tj": 988.040745396, "rows": 9, "rows_without_a_figure": 0}]
    assert len(ask(PAGES, "electric-vehicles", "--year", "all")["results"]) == 18


def absent_figures():
    printing = ask(PAGES, "use", "--sector", "printing")
    assert any(r["energy_tj"] is None for r in printing["results"])  # NULL in the file, never 0
    assert printing["meta"]["totals_by_year"][0]["rows_without_a_figure"] == sum(r["energy_tj"] is None for r in printing["results"])
    spare = [r for r in ask(PAGES, "use", "--sector-group", "industrial")["results"] if r["sector"] is None]
    assert spare and spare[0]["technology"] is None and spare[0]["anzsic"] == "B-E"
    nothing = ask(PAGES, "use", "--sector", "printing", "--fuel", "petrol")
    assert nothing["results"] == [] and nothing["meta"]["total"] == 0 and nothing["meta"]["totals_by_year"] == []


def questions():
    for argv in (["use", "--year", "1999"], ["use", "--year", "24"], ["use", "--fuel", "plutonium"], ["use", "--fuel", ""],
                 ["use", "--technology", "heat pump"], ["use", "--limit", "0"], ["use", "--offset", "9999"], [], ["use", "--colour", "red"]):
        assert code(PAGES, *argv) == 2, argv
    first = ask(PAGES, "electric-vehicles", "--limit", "5")
    second = ask(PAGES, "electric-vehicles", "--limit", "5", "--offset", "5")
    assert first["meta"]["truncated"] and first["meta"]["next_offset"] == 5 and not second["meta"]["truncated"]
    assert len(first["results"] + second["results"]) == 9 and first["meta"]["totals_by_year"] == second["meta"]["totals_by_year"]
    assert len(ask(PAGES, "labels")["results"]) == 9


def odd_files():
    for odd in ("lots", "", "nan"):
        answer = ask(altered("47.78543319", odd), "electric-vehicles")
        assert len(answer["results"]) == 8 and answer["meta"]["partial"] and answer["meta"]["skipped_count"] == 1
        assert answer["meta"]["totals_by_year"][0]["sum_tj"] is None  # no total over a broken file
    assert ask(altered("31/12/2024", "2024-12-31"), "labels")["meta"]["partial"]
    for bad in (altered("PeriodEndDate", "Ends"), altered("Terajoules - TJ", "PJ"), altered("31/12/", "", -1),
                {**PAGES, "EEUD-Data": CSV.splitlines(True)[0]}, {**PAGES, "energy-end-use-database": fixture("landing.html").replace(b".csv", b".zip")}):
        assert code(bad, "labels") == 6
    plainer = ask({**PAGES, "energy-end-use-database": fixture("landing.html").replace(b"Released on", b"Out")}, "labels")
    assert plainer["meta"]["edition"] is None and plainer["results"]


def checks():
    fixtures(), absent_figures(), questions(), odd_files()
    failures(PAGES, "electric-vehicles")
    assert base.fold("Ōtaki–Hawke’s") == "otaki hawke s"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(Path(cli.__file__).resolve().parents[1]))
