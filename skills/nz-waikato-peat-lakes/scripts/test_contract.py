#!/usr/bin/env python3
"""Offline checks of the lake catchment lookup against trimmed real replies."""
from pathlib import Path

import checks
import cli
import nzfetch
from checks import Source, ask, load

import contract_test

SKILL = Path(__file__).resolve().parents[1]
ALL = ("lakes", "catchments", "soils")
POINT = ["--at", "-37.94,175.303", "--json"]


def without(*names: str) -> dict:
    layers = load(*ALL)
    for layer in layers.values():
        if any(n in layer["url"] for n in names):
            layer["features"] = []
    return layers


def catchments() -> None:
    code, data = ask(cli.main, POINT, Source(load(*ALL)))
    rows = data["results"]
    units = {r["lake"]: r for r in rows if "lake" in r}
    assert code == 0 and units["Ngarotoiti"]["order_rank"] == 1 and units["Ngaroto"]["order_rank"] == 2
    assert units["Ngaroto"]["catchment_ha"] == 1873.6449 and units["Ngaroto"]["lake_type"] == "Peat"
    assert [r["soil_class"] for r in rows if "soil_class" in r] == ["Other Soil"], "a peat catchment is not peat soil"
    assert [r["catchment_ha"] for r in rows if "overlay" in r] == [504.364]
    assert data["meta"]["in_waipa_district_soil_map"] is True

    # Outside the district plan the soil is unknown, which is not the same as "not peat".
    code, data = ask(cli.main, POINT, Source(without("Waipa")))
    assert code == 0 and data["meta"]["in_waipa_district_soil_map"] is False and any("unknown here" in n for n in data["meta"]["notes"])
    code, data = ask(cli.main, POINT, Source(without("PeatLake")))
    assert code == 0 and any("Inside Waipā District, but not in" in n for n in data["meta"]["notes"])
    # Peat areas are drawn on top of Other Soil. Both come back, with a line that says what that means.
    layers = load(*ALL)
    soils = layers[cli.SOILS.url]["features"]
    soils.insert(0, {"attributes": {"FID": 3, "category": "Peat Soil"}})
    code, data = ask(cli.main, POINT, Source(layers))
    assert code == 0 and [r["soil_class"] for r in data["results"] if "soil_class" in r] == ["Peat Soil", "Other Soil"]
    assert any("maps peat soil here" in n for n in data["meta"]["notes"])
    # A soil map that failed says nothing about where the point is.
    code, data = ask(cli.main, POINT, Source(load(*ALL), fail={"Soil_Classes": nzfetch.FetchError("timed out")}))
    assert code == 0 and data["meta"]["partial"] is True and data["meta"]["in_waipa_district_soil_map"] is None
    assert not any("does not cover this point" in n for n in data["meta"]["notes"])

    layers = load("lakes")
    layers[cli.LAKES.url]["features"][0]["attributes"].update(FMU_LAKE_NAME="Te_Koutu", FMU_LAKE_TYPE="Riverine")
    code, data = ask(cli.main, ["--lake", "Lake Te Koutu", "--json"], Source(layers))
    assert code == 0 and [r["lake"] for r in data["results"]] == ["Te Koutu"]
    code, data = ask(cli.main, ["--type", "peat", "--json"], Source(layers))
    assert code == 0 and len(data["results"]) == 1
    code, data = ask(cli.main, ["--lake", "Te Koutu", "--type", "Peat", "--json"], Source(layers))
    assert code == 0 and not data["results"] and "type" in data["meta"]["notes"][0]
    code, data = ask(cli.main, ["--lake", "Taupo", "--json"], Source(layers))
    assert code == 0 and data["results"] == [] and "None of the 2 published" in data["meta"]["notes"][0]
    for argv in ([], ["--lake", "lake"], ["--lake", ""], ["--type", "salt"], ["--at", "175.303,-37.94"],
                 ["--at", "-37.9,175.3", "--type", "Peat"], ["--at", "-37.9,175.3", "--lake", "x"]):
        assert ask(cli.main, [*argv, "--json"], Source(load(*ALL)))[0] == 2, argv


if __name__ == "__main__":
    checks.everywhere()
    checks.standard(cli.main, ["--at", "-37.94,175.303"], list(ALL), paged=False, geojson=False)
    checks.standard(cli.main, ["--lake", "ngaroto"], ["lakes"], paged=False, geojson=False, stale=False)
    catchments()
    raise SystemExit(contract_test.run_contract_test(SKILL))
