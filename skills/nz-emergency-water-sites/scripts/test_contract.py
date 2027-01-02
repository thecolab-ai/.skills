#!/usr/bin/env python3
"""Offline tests on recorded rows from both lists, then the repository contract."""
from datetime import datetime
from pathlib import Path
import sys
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LAYERS = fixture("lists.json")
NAMES = {name: next(path for path in LAYERS if mark in path)
         for name, mark in (("porirua", "PCC_"), ("wellington", "Tank_Location"))}
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)


def service():
    return Service(LAYERS, lambda path, features, query: features)


def check():
    code, data = invoke(cli.main, service(), "sites", "--limit", "200")
    rows = data["results"]
    assert code == 0 and len(rows) == 20 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"].startswith("2025-05-22"), "the older list sets the date"
    assert [entry["latest_data"][:10] for entry in data["meta"]["sources"]] == ["2026-03-12", "2025-05-22"]
    assert "does not show that a site is set up" in data["meta"]["warnings"][-1]

    def role(location, comments=""):
        return [(row["role"], row["capacity_conflict"]) for row in rows
                if location in row["location"] and comments in (row["comments"] or "")]

    assert role("The Anchor Church") == [("tap stand", False), ("supply reserve", False)]
    assert role("Bradeys Reservoir") == [("reservoir", True)]  # 720,000 L described, 0 in the numbers
    assert role("6 The Yardarm") == [("tap stand", True)]  # 5,000 early, 0 in total
    assert ("not clear", False) in role("PCC Nursery")  # marked High, described as a supply point for other tanks
    assert ("spare unit", False) in role("PCC Nursery", "Three Spare")
    assert role("Mobile unit") == [("spare unit", True)]
    assert role("Pukarua Bay Library") == [("tap stand", False)]
    assert role("58-63 The Track") == [("reservoir", True)]  # equipment and comments are swapped
    assert role("Spicer Botanical") == [("reservoir", True)]
    assert role("106 Sievers Grove - Cannons") == [("mobile asset", False)] and role("2B Raiha Street Elsdon")[0][0] == "mobile asset"
    assert role("11 School Road") == [("tap stand", True)]  # an early capacity of 7
    assert role("Horouta Marae") == [("supply reserve", False)]
    church = next(row for row in rows if row["location"].startswith("The Anchor") and row["role"] == "tap stand")
    assert (church["activation"], church["capacity_days_1_to_3"], church["total_capacity"]) == ("High", 25000, 25000)
    spare = next(row for row in rows if row["location"] == "Mobile unit")
    assert spare["lat"] is None and spare["activation"] is None

    data = invoke(cli.main, service(), "sites", "--council", "wellington", "--find", "Johnsonville")[1]
    assert {row["equipment"] for row in data["results"]} == {"EM Tank 02", "EM Tank 42"}
    assert {row["role"] for row in data["results"]} == {"storage tank"} and len(data["meta"]["sources"]) == 1
    data = invoke(cli.main, service(), "sites", "--find", "Whitby", "--role", "tap stand", "--lat", "-41.1084", "--lon", "174.9021")[1]
    assert data["results"][0]["location"].startswith("The Anchor") and data["results"][0]["distance_m"] < 10
    assert len(data["results"]) == 2
    data = invoke(cli.main, service(), "sites", "--lat", "-41.1", "--lon", "174.9", "--limit", "200")[1]
    assert data["results"][-1]["distance_m"] is None and data["results"][0]["distance_m"] > 0
    page = invoke(cli.main, service(), "sites", "--limit", "10", "--offset", "19")[1]
    assert len(page["results"]) == 1 and page["meta"]["matched"] == 20

    # The list misspells several suburbs. A search for the real name still finds them, as published.
    for wanted in ("Pukerua Bay", "pukarua bay"):
        data = invoke(cli.main, service(), "sites", "--find", wanted)[1]
        assert [row["location"][:19] for row in data["results"]] == ["Pukarua Bay Library"], wanted
    assert cli.real_names("52, Bodmin Terrace, Cambourne") == "Camborne" and cli.real_names("4, Muri Road, Pukurua Bay") == "Pukerua"
    # A connection the council calls a community water supply point is one, even beside a reservoir. A total of 0 is no capacity.
    pope = "Reservoir Hydrant Connection - 70 mm hydrant coupling connection - Tap Stand - six way"
    assert cli.role_of(pope, "Community water supply point", "48B Pope Street Camborne", "High") == "tap stand"
    assert cli.odd_numbers(pope, 0, 0) and not cli.odd_numbers("25,000 L Tank", 0, 25000)
    # A nearest site in another city is said to be far.
    for lat, lon, far in (("-41.209", "174.908", True), ("-41.1339", "174.8406", False)):
        data = invoke(cli.main, service(), "sites", "--lat", lat, "--lon", lon)[1]
        assert ("run by another council would not show" in str(data["meta"]["warnings"])) is far

    code, data = invoke(cli.main, service(), "sites", "--find", "Petone")
    assert code == 0 and data["results"] == [] and "Other places are not covered" in data["meta"]["warnings"][0]
    for args in (("--role", "pond"), ("--council", "hutt"), ("--lat", "-41"), ("--find", "!"), ("--limit", "0")):
        assert invoke(cli.main, service(), "sites", *args)[0] == 2, args
    text = invoke(cli.main, service(), "sites", json_output=False)[1]
    assert "TAP STAND | " in text and "NUMBERS CONFLICT" in text and "activation: Buffer Supply" in text

    # One council failing is said out loud, and never read as an empty list.
    half = service()
    half.override = lambda path, query: arcgis.nzfetch.FetchError("timed out") if "PCC_" in path else None
    code, data = invoke(cli.main, half, "sites", "--find", "Whitby")
    assert code == 5 and data["results"] == []
    code, data = invoke(cli.main, half, "sites")
    assert code == 0 and data["results"] and data["meta"]["partial"]
    assert data["meta"]["warnings"][0].startswith("Porirua City Council's list was NOT read")
    empty = service()
    empty.layers[NAMES["wellington"]]["features"] = []
    data = invoke(cli.main, empty, "sites")[1]
    assert data["meta"]["partial"] and "Wellington City Council's list was NOT read" in data["meta"]["warnings"][0]

    odd = service()
    odd.layers[NAMES["porirua"]]["features"][0]["attributes"]["Location_Address"] = None
    odd.layers[NAMES["wellington"]]["features"][0]["attributes"]["Capacity_L"] = "lots"
    code, data = invoke(cli.main, odd, "sites")
    assert code == 0 and data["meta"]["skipped"] == 2 and data["meta"]["partial"] and len(data["results"]) == 18
    check_failures(cli.main, service(), "sites", "--council", "porirua")
    check_failures(cli.main, service(), "sites", "--council", "wellington")


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
