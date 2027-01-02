#!/usr/bin/env python3
"""Offline checks of the road surface lookup against trimmed real replies."""
from pathlib import Path

import checks
import cli
from checks import Source, ask, load

import contract_test

SKILL = Path(__file__).resolve().parents[1]


def council_roads(values: dict, where: str) -> bool:
    """The stand-in source holds council roads only: it has nothing recorded as a state highway."""
    if "1=0" in where:
        return False
    return "AND (assetRCAID IN" not in where and ("surfaceType = " not in where or f"surfaceType = '{values['surfaceType']}'" in where)


def missing_road_id():
    layers = load("sections")
    fields = layers[cli.SECTIONS.url]["metadata"]["fields"]
    fields[:] = [f for f in fields if f["name"] != "assetRoadID"]
    source = Source(layers, council_roads)
    code, data = ask(cli.main, ["--council", "Whakatane", "--json"], source)
    assert code == 0 and data["results"] and not any("assetRoadID" in q.get("orderByFields", "") for q in source.asked)


def sections() -> None:
    source = Source(load("sections"), council_roads)
    code, data = ask(cli.main, ["--road", "waikaremoana rd", "--council", "whakatane", "--json"], source)
    rows = {r["from_m"]: r for r in data["results"]}
    assert code == 0 and rows[890]["surface"] == "Unsealed" and rows[890]["to_m"] == 1980 and rows[890]["width_m"] == 5.1
    assert rows[890]["from_name"] == "END OF SEAL" and rows[890]["record_modified"] == "2026-09-03"
    assert rows[120]["surface"] == "Thin Surfaced Flexible" and rows[120]["start"]["latitude"] < -38 and rows[120]["end"]["longitude"] > 176
    where = [q["where"] for q in source.asked if q.get("resultOffset") == 0][0]
    assert "retiredDate > CURRENT_TIMESTAMP" in where and "TAName = 'Whakatane District'" in where and "NOT (assetRCAID IN" in where
    assert "fullRoadName IN ('WAIKAREMOANA ROAD')" in where and data["meta"]["highway_sections_left_out"] == 0

    code, data = ask(cli.main, ["--road", "Waikaremoana Road", "--surface", "unsealed", "--json"], Source(load("sections"), council_roads))
    assert code == 0 and {r["surface"] for r in data["results"]} == {"Unsealed"}
    code, data = ask(cli.main, ["--road", "Waikaremoana Road", "--surface", "sealed", "--json"], Source(load("sections"), council_roads))
    assert code == 2 and "Unsealed" in data["error"]["message"]
    # "Not in the dataset" and "in the dataset, but not unsealed" are different answers.
    code, data = ask(cli.main, ["--road", "Atlantis Road", "--json"], Source(load("sections"), council_roads))
    assert code == 0 and data["results"] == [] and "No road named" in data["meta"]["notes"][0]

    # Highway sections that were left out are counted, not hidden.
    code, data = ask(cli.main, ["--council", "Whakatane", "--json"], Source(load("sections")))
    assert data["meta"]["highway_sections_left_out"] == 6 and any("--include-highways" in n for n in data["meta"]["notes"])
    source = Source(load("sections"))
    code, data = ask(cli.main, ["--council", "Whakatane", "--include-highways", "--json"], source)
    assert code == 0 and "highway_sections_left_out" not in data["meta"] and not any("assetRCAID IN" in q.get("where", "") for q in source.asked)

    layers = load("sections")
    first, second = layers[cli.SECTIONS.url]["features"][:2]
    first["attributes"].update(surfaceType=None, width=0)
    second.pop("geometry")
    code, data = ask(cli.main, ["--council", "Whakatane", "--json"], Source(layers, council_roads))
    odd = {r["source_id"]: r for r in data["results"]}
    broken = odd[first["attributes"]["OBJECTID"]]
    assert code == 0 and broken["surface"] is None and broken["width_m"] is None and len(broken["issues"]) == 2
    assert odd[second["attributes"]["OBJECTID"]]["start"] is None and len(odd) == 6

    assert cli.council_name("Whanganui") == "wanganui"
    code, data = ask(cli.main, ["--council", "Auckland", "--json"], Source(load("sections")))
    assert code == 2 and "Not every council is in this dataset" in data["error"]["message"]
    for argv in ([], ["--surface", "unsealed"], ["--council", "Whakatane", "--surface", "gravel"], ["--road", "%"], ["--road", "x"]):
        assert ask(cli.main, [*argv, "--json"], Source(load("sections"), council_roads))[0] == 2, argv


if __name__ == "__main__":
    missing_road_id()
    checks.everywhere()
    checks.standard(cli.main, ["--near", "-38.62,176.97"], ["sections"], keep=council_roads)
    sections()
    raise SystemExit(contract_test.run_contract_test(SKILL))
