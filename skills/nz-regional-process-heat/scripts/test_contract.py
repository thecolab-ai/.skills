#!/usr/bin/env python3
"""Offline checks on 43 real rows of EECA's data file and the page that links to it."""
import sys
from pathlib import Path

import cli
from offline import ask, code, failures, fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

PAGE, DATA = fixture("page.html"), fixture("data.csv")
PAGES = {"regional-heat-demand-database/": PAGE, "data-August-2024.csv": DATA}


def data(old, new):
    assert old.encode() in DATA, old
    return {**PAGES, "data-August-2024.csv": DATA.replace(old.encode(), new.encode(), 1)}


def fixtures():
    dairy = ask(PAGES, "find", "--region", "canterbury", "--sector", "dairy")
    row, meta = dairy["results"][0], dairy["meta"]
    assert len(dairy["results"]) == 1 and (row["sites"], row["boilers"], row["fuel_demand_gwh_per_year"], row["installed_capacity_mw"]) == (7, 18, 1059.6644, 310.1)
    assert row["fuels"]["Coal"] == {"demand_gwh_per_year": 1019.09, "capacity_mw": 288.48} and len(row["fuels"]) == 7
    assert meta["latest_data"] == "2024-08-12" and meta["version"] == "3.0" and "2021 and 2022" in meta["data_collected"]
    hidden = ask(PAGES, "find", "--region", "bay of plenty")["results"][0]
    assert (hidden["sites"], hidden["boilers"]) == ("≤2", 6)


def questions():
    assert ask(PAGES, "find", "--sector", "food and beverage", "--region", "otago")["results"] == []
    assert {r["region"] for r in ask(PAGES, "find", "--region", "manawatu")["results"]} == {"Manawatū-Whanganui"}
    coal = ask(PAGES, "find", "--fuel", "coal", "--sector", "education")
    assert all(list(r["fuels"]) == ["Coal"] and any(r["fuels"]["Coal"].values()) for r in coal["results"]) and coal["meta"]["total"] >= 2
    assert not coal["meta"]["partial"] and ask(PAGES, "labels")["results"][0]["fuels"][:2] == ["Natural Gas", "By Products"]
    for argv in (["--region", "atlantis"], ["--sector", "manufacturing"], ["--fuel", "wind"], ["--region="], ["--limit", "0"], ["--offset", "500"]):
        assert code(PAGES, "find", *argv) == 2, argv
    page = ask(PAGES, "find", "--limit", "40")
    assert page["meta"]["truncated"] and page["meta"]["total"] == 43 and len(ask(PAGES, "find", "--offset", "40")["results"]) == 3


def odd_files():
    changed = PAGE.replace(b"12th of August 2024", b"date pending")
    assert changed != PAGE
    about = ask({**PAGES, "regional-heat-demand-database/": changed}, "labels")["meta"]
    assert about["version"] is None and "latest_data" not in about
    assert code({**PAGES, "data-August-2024.csv": DATA + b'\n"cut'}, "find") == 6
    assert ask(data("Education,24,28", "Education,-1,28"), "find")["meta"]["partial"]
    assert ask(PAGES, "find", "--region", "canterbury", "--sector", "dairy", "--fuel", "biomass")["results"] == []
    for old, new in (("1059.6644", ""), ("Education,24,28", "Education,many,28"), ("Metals,12,16,640.3986", "Metals,12,16,-640.3986")):
        odd = ask(data(old, new), "find")
        assert odd["meta"]["partial"] and odd["meta"]["skipped_count"] == 1 and odd["meta"]["total"] == 42, old
    for bad in (data("CoalDemandGWh", "CoalDemandPJ"), data("SiteCount", "Sites"), {**PAGES, "data-August-2024.csv": DATA[:300]},
                {**PAGES, "regional-heat-demand-database/": PAGE.replace(b".csv", b".zip")}):
        assert code(bad, "find") == 6
    undated = ask({**PAGES, "regional-heat-demand-database/": PAGE.replace(b"Released", b"Out")}, "find")["meta"]
    assert undated["version"] is None and "latest_data" not in undated


def checks():
    fixtures(), questions(), odd_files()
    failures(PAGES, "find")


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(Path(cli.__file__).resolve().parents[1]))
