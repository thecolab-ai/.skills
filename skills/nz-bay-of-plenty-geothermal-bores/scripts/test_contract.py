#!/usr/bin/env python3
"""Offline tests on recorded bores, then the repository contract."""
from datetime import datetime
from pathlib import Path
import re
import sys
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LAYERS = fixture("layer.json")
KEY = next(iter(LAYERS))
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
SIZE = len(LAYERS[KEY]["features"])


def select(path, features, query):
    assert query["where"].startswith("BoreType = 'Geothermal'")
    wanted = re.search(r"UPPER\(BOPRC_Ref\) = '((?:[^']|'')*)'$", query["where"])
    if " AND " in query["where"]:
        assert wanted, query["where"]
        name = wanted[1].replace("''", "'")
        return [f for f in features if f["attributes"]["BOPRC_Ref"].upper() == name]
    return features


def service():
    return Service(LAYERS, select)


def check():
    # Values copied from the level column by mistake: too hot for the depth. True hot bores are not flagged.
    for heat, depth, wrong in ((800, 31, True), (315, 55, True), (283, 74, True), (220, 186, False), (226, 140.8, False),
                               (190, None, False), (800, None, True), (106.2, 79.9, False)):
        assert cli.too_hot(heat, depth) is wrong, (heat, depth)
    odd = service()
    row = next(iter(odd.layers.values()))["features"][0]
    row["attributes"].update(BOPRC_Ref="RR10167", BoreTemp_degC=283, BoreDepth_m=74)
    found = [r for r in invoke(cli.main, odd, "bores")[1]["results"] if r["reference"] == "RR10167"]
    assert found[0]["temperature_c"] == 283 and "at 74 m deep" in found[0]["check"]

    code, data = invoke(cli.main, service(), "bore", "rr347")
    row = data["results"][0]
    assert code == 0 and (row["depth_m"], row["temperature_c"], row["bore_status"], row["record_status"]) == (
        79.9, 106.2, "Grouted", "Active")
    assert (row["lat"], row["lon"]) == (-38.135293, 176.252887) and "check" not in row
    code, data = invoke(cli.main, service(), "bore", "BN-4550")
    assert data["results"][0]["temperature_c"] is None and data["results"][0]["geothermal_field"] is None
    code, data = invoke(cli.main, service(), "bore", "ZZ9")
    assert code == 0 and data["results"] == [] and "ZZ9" in data["meta"]["warnings"][0]
    # A quote in the reference stays inside the text it is compared with.
    assert invoke(cli.main, service(), "bore", "x' OR '1'='1")[1]["results"] == []

    every = invoke(cli.main, service(), "bores", "--limit", "700")[1]
    assert every["meta"]["returned"] == SIZE == every["meta"]["matched"]
    odd_heat = [row for row in every["results"] if "check" in row]
    assert {row["temperature_c"] for row in odd_heat} == {0, 800}
    early = [row["drilled"] for row in every["results"] if row["drilled"]]
    assert min(early) < "1950" and all(re.fullmatch(r"\d{4}-\d\d-\d\d", day) for day in early)
    assert "last_edited_user" not in str(every) and "BoreSubmissionComment" not in str(every)

    rotorua = invoke(cli.main, service(), "bores", "--field", "ROTORUA")[1]
    assert rotorua["results"] and {row["geothermal_field"] for row in rotorua["results"]} == {"Rotorua"}
    assert "have no field recorded" in rotorua["meta"]["warnings"][1]
    assert invoke(cli.main, service(), "bores", "--field", "rotoma")[1]["results"][0]["geothermal_field"] == "Rotomā"
    assert all(row["geothermal_field"] is None
               for row in invoke(cli.main, service(), "bores", "--field", "none")[1]["results"])
    assert {row["bore_status"] for row in invoke(cli.main, service(), "bores", "--state", "shut")[1]["results"]} == {"Shut"}
    for wrong in (("--field", "Atlantis"), ("--state", "Broken"), ("--lat", "-38.1"), ("--within", "5"),
                  ("--lat", "-38.1", "--lon", "176.2"), ("--bbox", "176.27,-38.12,176.23,-38.16"),
                  ("--limit", "0"), ("--lat", "-38.1", "--lon", "176.2", "--within", "9", "--bbox", "176,-39,177,-38")):
        assert invoke(cli.main, service(), "bores", *wrong)[0] == 2, wrong
    code, data = invoke(cli.main, service(), "bores", "--field", "Rotomā", "--state", "Shut")
    assert code == 0 and data["results"] == [] and "No geothermal bore" in data["meta"]["warnings"][-1]

    near = invoke(cli.main, service(), "bores", "--lat", "-38.1353", "--lon", "176.2529", "--within", "50000")[1]["results"]
    assert near[0]["reference"] == "RR347" and near[0]["distance_m"] < 10
    assert [row["distance_m"] for row in near] == sorted(row["distance_m"] for row in near)
    box = invoke(cli.main, service(), "bores", "--bbox", "176.25,-38.14,176.26,-38.13")[1]["results"]
    assert "RR347" in [row["reference"] for row in box] and all(176.25 <= row["lon"] <= 176.26 for row in box)

    first = invoke(cli.main, service(), "bores", "--limit", "5")[1]
    assert first["meta"]["more_available"] and first["meta"]["next_offset"] == 5
    last = invoke(cli.main, service(), "bores", "--limit", "5", "--offset", "10")[1]
    assert not last["meta"]["more_available"] and last["meta"]["returned"] == SIZE - 10
    beyond = invoke(cli.main, service(), "bores", "--offset", "900")[1]
    assert beyond["results"] == [] and beyond["meta"]["matched"] == SIZE

    odd = service()
    odd.layers[KEY]["features"][0]["attributes"]["BoreDepth_m"] = "deep"
    del odd.layers[KEY]["features"][1]["geometry"]
    code, data = invoke(cli.main, odd, "bores", "--limit", "5")
    assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped"] == 1 and data["meta"]["next_offset"] == 5
    data = invoke(cli.main, odd, "bores", "--bbox", "176,-39,178,-37")[1]
    assert "1 bores have no position" in str(data["meta"]["warnings"])

    totals = invoke(cli.main, service(), "counts")[1]["results"]
    assert sum(row["bores"] for row in totals) == SIZE
    empty = service()
    empty.layers[KEY]["features"] = []
    for args in (("bores",), ("counts",), ("bore", "RR347")):
        assert invoke(cli.main, empty, *args)[0] == 6
        check_failures(cli.main, service(), *args)
    code, shown = invoke(cli.main, service(), "bore", "BN-4550", json_output=False)
    assert "temperature not recorded" in shown


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
