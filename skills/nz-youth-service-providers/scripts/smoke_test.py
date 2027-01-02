#!/usr/bin/env python3
"""Offline checks on a saved sample of the page, then two live requests."""
from __future__ import annotations

from unittest.mock import patch

import cli
import runtime
from check_tools import FIXTURES, failures, invoke, live

PAGE = (FIXTURES / "providers.html").read_text(encoding="utf-8")


def ask(page: str, *args):
    with patch.object(runtime.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        return invoke(cli, *args)


def names(data) -> list[str]:
    return [row["name"] for row in data["results"]]


def check_fixture() -> None:
    code, data = ask(PAGE, "area", "glen innes")
    row, = data["results"]
    assert code == 0 and row["name"] == "Blue Light \u2013 Auckland" and row["phone"] == "0800 258 354"
    assert row["matched_areas"] == ["Glen Innes"] and "Papakura" in row["office_address"]
    assert data["meta"]["total"] == 12 and data["meta"]["general_enquiries"]["phone"] == "0800 559 009"

    # The office is in Papakura but the provider does not cover it.
    code, data = ask(PAGE, "area", "Papakura")
    assert names(data) == ["Solomon Group \u2013 Auckland"] and "Blue Light" in data["meta"]["office_only"][0]
    row, = ask(PAGE, "area", "Clendon")[1]["results"][1:]
    assert row["matched_areas"] == ["Clendon (YP/YPP)"]

    # Macrons, "Mt" and places named inside brackets. Part of a word is not a match.
    assert names(ask(PAGE, "area", "Taupo")[1]) == ["EmployNZ (Taup\u014d)"]
    assert names(ask(PAGE, "area", "Mt Eden")[1]) == ["Youthline \u2013 Auckland"]
    row, = ask(PAGE, "area", "Queenstown")[1]["results"]
    assert row["matched_areas"][0].startswith("Central Otago (including Queenstown") and row["areas_covered"][-1].endswith("Roxburgh)")
    code, data = ask(PAGE, "area", "Eden Park")
    assert code == 0 and data["results"] == [] and "No provider lists" in data["meta"]["notes"][1]
    assert "also a region" in ask(PAGE, "area", "Auckland")[1]["meta"]["notes"][-1]

    # Limits are kept, and the national enquiries record is not an Auckland provider.
    code, data = ask(PAGE, "providers", "--region", "Canterbury")
    assert {row["limits"] for row in data["results"]} == {"NEET only"}
    assert "Youth Service" not in names(ask(PAGE, "providers", "--region", "Auckland")[1])
    assert names(ask(PAGE, "providers", "--search", "blue light")[1]) == ["Blue Light \u2013 Auckland"]
    code, data = ask(PAGE, "regions")
    assert len(data["results"]) == 15 and {"region": "Southland", "providers": 0} in data["results"]
    for bad in (["providers", "--region", "Queenstown"], ["providers", "--region", ""], ["area", " "], ["area"]):
        assert ask(PAGE, *bad)[0] == 2

    # A provider that names no areas is still listed, and the area command says so.
    silent = PAGE.replace('"areas": "Glen Innes, Highland Park, Panmure"', '"areas": null')
    code, data = ask(silent, "area", "Glen Innes")
    assert code == 0 and not data["results"] and "Blue Light" in data["meta"]["notes"][-1] and not data["meta"]["partial"]
    assert len(ask(silent, "providers", "--region", "Auckland")[1]["results"]) == 4

    # One odd listing is set aside and named, and a count that does not add up is reported.
    odd = PAGE.replace('"phone": "0800 258 354",\n"region": "Auckland"', '"phone": "0800 258 354",\n"region": "Atlantis"')
    code, data = ask(odd, "area", "Glen Innes")
    assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped"][0]["record"].startswith("Blue Light")
    code, data = ask(PAGE.replace('"name": "Canterbury"', '"title": "Canterbury"'), "area", "Glen Innes")
    assert code == 0 and len(data["results"]) == 1 and data["meta"]["skipped"]
    short = PAGE.replace('<div class="find-your-region__block">', "<div>", 1)
    assert ask(short, "regions")[1]["meta"]["partial"]
    for page in (PAGE.replace("find-your-provider-data", "moved"), PAGE.replace('"region"', '"area"'),
                 PAGE.replace("</html>", ""), PAGE.replace('"id": 1,', '"id": 1'), "<html><body>Sorry</body></html>"):
        assert ask(page, "providers")[0] == 6
    failures(cli, "area", "Glen Innes")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: areas, offices, limits, regions, odd records and failures")

    def covers(data):
        assert data["results"] and all(row["matched_areas"] and row["phone"] for row in data["results"])

    ok = live(cli, "Papakura", ["area", "Papakura"], covers)
    ok &= live(cli, "all providers", ["providers"], lambda data: [data["results"][20]["areas_covered"][0]])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
