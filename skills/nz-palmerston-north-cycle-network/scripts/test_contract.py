#!/usr/bin/env python3
"""Offline checks of the cycle network lookup against trimmed real replies."""
from pathlib import Path

import checks
import cli
from checks import Source, ask, load

import contract_test

SKILL = Path(__file__).resolve().parents[1]


def sections() -> None:
    code, data = ask(cli.main, ["--street", "Ruahine Street", "--json"], Source(load("sections")))
    rows = {r["source_id"]: r for r in data["results"]}
    assert code == 0 and set(rows) == {1, 100, 156}, "upper and mixed case names of one street are found together"
    assert rows[1]["facility"] == "Buffered cycle lane" and rows[1]["length_m"] == 823.3 and rows[1]["to"] == "TREMAINE AV"
    assert rows[156]["from"] is None and "issues" not in rows[156]
    code, data = ask(cli.main, ["--all", "--json"], Source(load("sections")))
    nameless = next(r for r in data["results"] if r["source_id"] == 139)
    assert code == 0 and len(data["results"]) == 5 and nameless["road_name"] is None and "no road or path name" in nameless["issues"][0]
    assert any("working notes" in n for n in data["meta"]["notes"]) and not any("Proposed" in n for n in data["meta"]["notes"])

    layers = load("sections")
    layers[cli.NETWORK.url]["features"][0]["attributes"].update(STATUS="Proposed", CONDITION_STATUS="Needs upgrading")
    layers[cli.NETWORK.url]["features"][1]["attributes"].update(STATUS="Under construction")
    code, data = ask(cli.main, ["--status", "Proposed", "--json"], Source(layers))
    assert code == 0 and [r["status"] for r in data["results"]] == ["Proposed"] and any("not existing facilities" in n for n in data["meta"]["notes"])
    code, data = ask(cli.main, ["--needs-upgrading", "--json"], Source(layers))
    assert code == 0 and len(data["results"]) == 1
    code, data = ask(cli.main, ["--street", "Albert", "--json"], Source(layers))
    assert code == 0 and "new to this skill" in data["results"][0]["issues"][0]
    code, data = ask(cli.main, ["--type", "SHARED PATH", "--limit", "1", "--json"], Source(load("sections")))
    assert code == 0 and data["meta"]["total_matches"] == 2 and data["meta"]["next_offset"] == 1 and data["meta"]["partial"] is True
    code, data = ask(cli.main, ["--street", "Lambton Quay", "--json"], Source(load("sections")))
    assert code == 0 and data["results"] == [] and "None of the 5 network sections" in data["meta"]["notes"][0]
    empty = load("sections")
    empty[cli.NETWORK.url]["features"] = []
    code, data = ask(cli.main, ["--type", "Shared path", "--json"], Source(empty))
    assert code == 0 and data["results"] == []
    assert ask(cli.main, ["--all", "--type", "", "--json"], Source(layers))[0] == 2
    with checks.patch.object(cli.arcgis, "distinct", return_value=(["Shared path"], False)):
        assert ask(cli.main, ["--type", "Shared path", "--json"], Source(layers))[0] == 6
    for argv in ([], ["--street", ""], ["--street", "%"], ["--type", "velodrome"], ["--status", "planned"], ["--all", "--radius-m", "5"]):
        assert ask(cli.main, [*argv, "--json"], Source(load("sections")))[0] == 2, argv


if __name__ == "__main__":
    checks.everywhere()
    checks.standard(cli.main, ["--all"], ["sections"])
    sections()
    raise SystemExit(contract_test.run_contract_test(SKILL))
