#!/usr/bin/env python3
"""Offline checks of the queries, grouping, names, warnings and failures."""
from copy import deepcopy
import json
from pathlib import Path

import cli
from fake_arcgis import Service, failures, fixture, run

from contract_test import audit_skill

LAYERS = fixture("layers.json")
STOPS, HAMILTON, REGIONAL = LAYERS
AREA = ("--near=-37.78675,175.2779", "--radius-m", "20")


def checks():
    service = Service(LAYERS)
    data = run(cli, ["area", *AREA], service)
    rows = {row["route_name"]: row for row in data["results"]}
    assert [row["route_name"] for row in data["results"]] == ["Meteor", "Northern Connector", "Raglan", "Cambridge", "Flagstaff"]
    # A stop shared by two routes is under both. A route that only passes has none.
    assert rows["Meteor"]["stops_here"] == [{"stop_id": "14001224", "stop_name": "Transport Centre (Bryce St, Platform 3)",
                                             "lon": 175.277871, "lat": -37.786731}]
    assert rows["Raglan"]["stops_here"][0]["stop_id"] == "14001224" and rows["Raglan"]["passes_here"] is False
    assert rows["Cambridge"]["stops_here"] == [] and rows["Cambridge"]["passes_here"] is True
    # Only the variants through this area lend their signs.
    assert rows["Flagstaff"]["destination_signs"] == ["To Flagstaff (via River Road and Dio)"]
    assert len(rows["Meteor"]["destination_signs"]) == 2 and rows["Meteor"]["network"] == "Hamilton"
    meta = data["meta"]
    assert meta["routes_with_a_stop"] == 3 and meta["total"] == 5 and meta["latest_data"] == "2026-12-23"
    assert "no mapped stop" in str(meta["warnings"]) and "not a timetable" in str(meta["warnings"])
    for path, params in service.calls:
        if path.endswith("/query") and "outStatistics" not in params:
            assert "distance" in params, "every layer must be asked about the same area"

    box = run(cli, ["area", "--bbox", "175.2777,-37.7869,175.2781,-37.7866"], Service(LAYERS))
    assert [row["route_name"] for row in box["results"]] == [row["route_name"] for row in data["results"]]

    # Nothing here is an answer. It needs the lines out of the area as well.
    away = deepcopy(LAYERS)
    for name in (HAMILTON, REGIONAL):
        for feature in away[name]["features"]:
            feature["in_area"] = False
    empty = run(cli, ["area", "--near=-37.5,175.9"], Service(away))
    assert empty["results"] == [] and empty["meta"]["total"] == 0 and "No mapped route or stop" in str(empty["meta"]["warnings"])

    # Broken macrons are repaired, and found with or without one.
    for asked in ("pokeno", "P\u014dkeno", "gateway park"):
        found = run(cli, ["stop", asked], Service(LAYERS))["results"]
        assert [row["stop_name"] for row in found] == ["Opp 8 Gateway Park Dr, P\u014dkeno"], found
    assert cli.repair("Caf\u00e9 Rd") == "Caf\u00e9 Rd" and cli.repair("T\u0101m\u0101hana St") == "T\u0101m\u0101hana St"
    found = run(cli, ["stop", "14001224"], Service(LAYERS))["results"]
    assert [route["route_name"] for route in found[0]["routes"]] == ["Meteor", "Raglan"]
    found = run(cli, ["stop", "bryce st", "--limit", "1"], Service(LAYERS))
    assert found["meta"]["total"] == 2 and found["meta"]["next_offset"] == 1 and len(found["results"]) == 1

    # A full name wins over a longer one that contains it.
    found = run(cli, ["route", "flagstaff"], Service(LAYERS))["results"]
    assert found[0]["route_id"] == "9022" and found[0]["stops"] == []
    found = run(cli, ["route", "4602"], Service(LAYERS))["results"][0]
    assert found["route_name"] == "Cambridge" and len(found["stops"]) == 2
    assert "Flagstaff; Flagstaff North" in run(cli, ["route", "flagst"], Service(LAYERS), 2)["error"]["message"]
    assert "Raglan" in run(cli, ["route", "zebra"], Service(LAYERS), 2)["error"]["message"]
    assert len(run(cli, ["routes"], Service(LAYERS))["results"]) == 7

    for bad in ([], ["area"], ["area", *AREA, "--bbox", "175,-38,176,-37"], ["area", "--near=-36.0,190"], ["area", "--near=-41.3,174.8"],
                ["area", *AREA[:1], "--radius-m", "5000"], ["area", "--bbox", "175,-38,176,-37", "--radius-m", "50"], ["stop", "99999999"],
                ["stop", "zz"], ["stop", "zebra crossing"], ["stop", ""], ["stop", "x' OR '1'='1"], ["route", ""], ["routes", "--limit", "2"]):
        run(cli, bad, Service(LAYERS), 2)

    # One odd record is named and the rest still answer.
    for name, key, value, count in ((STOPS, "STOP_ID", None, 1), (HAMILTON, "TRIP_HEADSIGN_NAME", None, 1), (HAMILTON, "LAST_UPDATED", "x", 1)):
        odd = deepcopy(LAYERS)
        feature = next(f for f in odd[name]["features"] if f["attributes"]["ROUTE_ID"] == "19537")
        feature["attributes"][key] = value
        data = run(cli, ["area", *AREA], Service(odd))
        assert len(data["results"]) == 5 and len(data["meta"]["skipped"]) == count
        assert data["meta"]["skipped"][0]["record"] == feature["attributes"]["OBJECTID"] and "Partial answer" in data["meta"]["warnings"][0]

    short = failures(cli, ["area", *AREA], LAYERS)
    run(cli, ["area", *AREA], Service(LAYERS, short), 6)

    def everywhere(path, params, reply):
        return Service(LAYERS).answer(path, {k: v for k, v in params.items() if k != "geometry"}) if "geometry" in params else reply
    run(cli, ["area", *AREA], Service(LAYERS, everywhere), 6)

    old = deepcopy(LAYERS)
    for name in (HAMILTON, REGIONAL):
        for feature in old[name]["features"]:
            feature["attributes"]["LAST_UPDATED"] = 1700006400000
    assert "over 60 days old" in str(run(cli, ["area", *AREA], Service(old))["meta"]["warnings"])


def regression():
    # A missing regional date cannot be substituted with Hamilton's.
    odd = deepcopy(LAYERS)
    for feature in odd[REGIONAL]["features"]:
        feature["attributes"]["LAST_UPDATED"] = None
    data = run(cli, ["routes"], Service(odd))
    assert "latest_data" not in data["meta"] and "undated" in str(data["meta"]["warnings"])
    def malformed(path, params, reply):
        if params.get("resultOffset") == "0" and "STOP_ID" in params["outFields"]:
            reply["features"][0]["geometry"] = ["bad"]
        return reply
    data = run(cli, ["area", *AREA], Service(LAYERS, malformed))
    assert data["results"] and data["meta"]["skipped"]
    second = run(cli, ["stop", "ryce st", "--offset", "1"], Service(LAYERS))
    assert second["meta"]["total"] == 2 and len(second["results"]) == 1


if __name__ == "__main__":
    regression()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("source_behaviour")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
