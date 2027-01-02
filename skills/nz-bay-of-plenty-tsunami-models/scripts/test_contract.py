#!/usr/bin/env python3
"""Offline tests on recorded answers from the three maps, then the repository contract."""
from datetime import datetime
from pathlib import Path
import sys
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LAYERS = fixture("maps.json")
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
BEACH, STREET = ("--lat", "-37.631", "--lon", "176.183"), ("--lat", "-37.637", "--lon", "176.183")


def select(path, features, query):
    """The service's own answers at two points in Mount Maunganui on 30 December 2026."""
    if query["geometry"] == "176.183,-37.631":
        return features
    assert query["geometry"] == "176.183,-37.637"
    if "distance" in query:
        assert query["units"] == "esriSRUnit_Meter"
        return features if "2500ARI" in path or float(query["distance"]) >= 400 else []
    return features if "2500ARI" in path else []


def service():
    return Service(LAYERS, select)


def check():
    code, data = invoke(cli.main, service(), "at", *BEACH)
    assert code == 0 and not data["meta"]["partial"]
    assert all(row["checked"] for row in data["results"])
    assert [(row["scenario"], row["inside"], row["zone_label"]) for row in data["results"]] == [
        ("2 m wave", True, "Red"), ("5 m wave", True, "Orange"), ("2,500-year", True, "Yellow")]
    assert "not evacuation zones" in data["meta"]["warnings"][-1] and "2024/139" in data["meta"]["study"]
    assert data["meta"]["latest_data"].startswith("2026-04-21") and "BY-ND" in data["meta"]["licence"]
    assert all("depth" not in key for row in data["results"] for key in row)

    code, data = invoke(cli.main, service(), "at", *STREET, "--within", "100")
    assert [(row["inside"], row["mapped_nearby"]) for row in data["results"]] == [(False, False), (False, False), (True, True)]
    assert data["meta"]["warnings"][0].startswith("Outside a modelled area does not mean safe")
    assert [row["mapped_nearby"] for row in invoke(cli.main, service(), "at", *STREET, "--within", "500")[1]["results"]] == [True] * 3
    assert "mapped_nearby" not in invoke(cli.main, service(), "at", *STREET)[1]["results"][0]
    text = invoke(cli.main, service(), "at", *STREET, "--within", "100", json_output=False)[1]
    assert "2,500-year | INSIDE" in text and "does not come within" in text and "does not mean safe" in text

    # Beyond the maps there is no answer, not a clear "no".
    code, data = invoke(cli.main, service(), "at", "--lat", "-41.29", "--lon", "174.78")
    assert code == 0 and [row["inside"] for row in data["results"]] == [None] * 3 and "beyond the maps" in data["meta"]["warnings"][0]
    assert not any(row["checked"] for row in data["results"] + data["meta"]["sources"])
    assert "NO ANSWER" in invoke(cli.main, service(), "at", "--lat", "-41.29", "--lon", "174.78", json_output=False)[1]

    # Whiritoa beach is inside the box around the maps but in Waikato, which was not modelled: no answer, not "no".
    edge = Service(LAYERS, lambda path, features, query: [])
    whiritoa = ("at", "--lat", "-37.2856", "--lon", "175.9066", "--within", "300")
    data = invoke(cli.main, edge, *whiritoa)[1]
    assert [row["inside"] for row in data["results"]] == [None] * 3 and "beyond the maps" in data["meta"]["warnings"][0]
    assert not any("mapped_nearby" in row for row in data["results"])
    # Anything the maps do show still wins there, and Waihi Beach and Potikirua are in the region.
    assert all(row["inside"] for row in invoke(cli.main, Service(LAYERS, lambda path, features, query: features), *whiritoa)[1]["results"])
    assert cli.in_region(-37.412, 175.9415) and cli.in_region(-37.555, 178.07) and not cli.in_region(-37.29, 175.91)

    # One map failing, or answering for another item, leaves the others standing and itself unanswered.
    for broken in (arcgis.nzfetch.FetchError("timed out"), {"error": {"code": 500, "message": "failed"}}):
        half = service()
        half.override = lambda path, query, broken=broken: broken if "5mWave" in path else None
        code, data = invoke(cli.main, half, "at", *BEACH)
        assert code == 0 and data["meta"]["partial"] and [row["inside"] for row in data["results"]] == [True, None, True]
        assert data["results"][1]["checked"] is False and data["meta"]["warnings"][0].startswith("The 5 m wave map was NOT checked")

    # A shape with no colour still counts as a hit.
    plain = service()
    next(iter(plain.layers.values()))["features"][0]["attributes"]["Zone"] = None
    row = next(row for row in invoke(cli.main, plain, "at", *BEACH)[1]["results"] if row["zone_label"] is None)
    assert row["inside"] is True
    for args in (("--lat", "176.183", "--lon", "-37.631"), ("--lat", "-37.6"), (*BEACH, "--within", "0"), (*BEACH, "--within", "9999")):
        assert invoke(cli.main, service(), "at", *args)[0] == 2, args
    check_failures(cli.main, service(), "at", *BEACH)


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
