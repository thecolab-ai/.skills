#!/usr/bin/env python3
"""Offline tests on recorded flood records, then the repository contract."""
from datetime import datetime
from pathlib import Path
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
FLOODED = ("at", "--lat", "-39.498627", "--lon", "176.846971")
DRY = ("at", "--lat", "-39.64", "--lon", "176.84")


def select(path, features, query):
    """The recorded polygons sit at one spot. A distance search there finds the rest."""
    found = [f for f in features if f["attributes"]["Status"] == "Current"]
    if "Status = 'Current'" not in query["where"]:
        raise AssertionError("history must never be asked for")
    if "geometry" not in query:
        return found
    assert query["geometryType"] == "esriGeometryPoint" and query["inSR"] == "4326"
    assert query["spatialRel"] == "esriSpatialRelIntersects"
    lon, lat = map(float, query["geometry"].split(","))
    if (lat, lon) != (-39.498627, 176.846971):
        return []
    return found if "distance" in query else found[:1]


def service():
    return Service(LAYERS, select)


def check():
    code, data = invoke(cli.main, service(), *FLOODED)
    assert code == 0 and data["results"] == [{
        "event": "NIWE Feb 2023", "version": 17, "also_called": "Cyclone Gabrielle", "relation": "inside",
        "observation_method": "Photo Interpretation, Ground Survey", "mapped_areas": 1}]
    assert data["meta"]["latest_data"] == "2026-12-22T16:11:27+13:00" and "no depth" in str(data["meta"]["warnings"])
    # The point reaches the service on every record request.
    sent = service()
    invoke(cli.main, sent, *FLOODED)
    asked = [query for path, query in sent.calls if path.endswith("/query")]
    assert asked and all(query["geometry"] == "176.846971,-39.498627" for query in asked)

    near = invoke(cli.main, service(), *FLOODED, "--within", "500")[1]["results"]
    assert [(row["relation"], row["mapped_areas"]) for row in near] == [
        ("inside", 1), ("nearby", len(LAYERS[KEY]["features"]) - 1)]

    # A point with no record is a full answer that does not claim the place stayed dry.
    code, data = invoke(cli.main, service(), *DRY)
    assert code == 0 and data["results"] == [] and not data["meta"]["partial"]
    assert "not proof" in data["meta"]["warnings"][0]
    assert "within 300 m" in invoke(cli.main, service(), *DRY, "--within", "300")[1]["meta"]["warnings"][0]
    # The same silence from a layer with no current records is a changed source.
    renamed = service()
    for feature in renamed.layers[KEY]["features"]:
        feature["attributes"]["Status"] = "Latest"
    assert invoke(cli.main, renamed, *DRY)[0] == 6 and invoke(cli.main, renamed, "events")[0] == 6

    # Outside the mapped region, swapped coordinates and bad distances are errors.
    for lat, lon in (("-36.85", "174.76"), ("176.84", "-39.64"), ("nan", "176"), ("x", "176")):
        assert invoke(cli.main, service(), "at", "--lat", lat, "--lon", lon)[0] == 2
    assert invoke(cli.main, service(), "at", "--lat", "-39.6")[0] == 2
    for metres in ("0", "2001", "1.5"):
        assert invoke(cli.main, service(), *DRY, "--within", metres)[0] == 2

    # Places near Hawke's Bay that these councils did not map get no "nothing recorded" answer.
    for lat, lon in (("-38.6623", "178.0176"), ("-38.47", "177.87"), ("-40.207", "176.1"), ("-38.69", "176.07")):
        code, data = invoke(cli.main, service(), "at", "--lat", lat, "--lon", lon)
        assert code == 2 and "outside Hawke's Bay" in data["error"]["message"], (lat, lon)
    for lat, lon in ((-39.05, 177.42), (-39.99, 176.54), (-39.4275, 176.8736), (-39.49, 176.92), (-38.80, 177.15)):
        assert cli.in_region(lat, lon), (lat, lon)
    # One odd shape near the point does not hide the good answer at it.
    odd = Service(LAYERS, lambda path, features, query: features[:2] if "distance" in query else features[:1])
    odd.layers[KEY]["features"][1]["attributes"]["Event"] = None
    code, data = invoke(cli.main, odd, *FLOODED, "--within", "50")
    assert code == 0 and [row["relation"] for row in data["results"]] == ["inside"] and data["meta"]["skipped"] == 1

    rows = invoke(cli.main, service(), "events")[1]["results"]
    assert len(rows) == 1 and rows[0]["mapped_areas"] == len(LAYERS[KEY]["features"])

    # A later event is listed by its own name. An odd record is named and skipped.
    later = service()
    later.layers[KEY]["features"][1]["attributes"].update(Event="Example June 2027", Version=1)
    later.layers[KEY]["features"][2]["attributes"]["Event"] = None
    code, data = invoke(cli.main, later, "events")
    assert code == 0 and [row["event"] for row in data["results"]] == ["Example June 2027", "NIWE Feb 2023"]
    assert data["results"][0]["also_called"] is None and data["meta"]["partial"] and data["meta"]["skipped"] == 1

    code, shown = invoke(cli.main, service(), *DRY, json_output=False)
    assert code == 0 and "0 of 0 matching" in shown and "not proof" in shown
    check_failures(cli.main, service(), *FLOODED)
    check_failures(cli.main, service(), "events")


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
