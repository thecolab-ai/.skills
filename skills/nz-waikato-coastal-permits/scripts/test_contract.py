#!/usr/bin/env python3
"""Offline checks of the queries, grouping, warnings and failures."""
from copy import deepcopy
import json
from pathlib import Path

import cli
from cli import arcgis
from fake_arcgis import Service, failures, fixture, run

from contract_test import audit_skill

LAYERS = fixture("layers.json")
PERMITS, APPLICATIONS = LAYERS
AREA = ("--near=-36.835,175.710", "--radius-km", "2")


def checks():
    # Two mapped points of one consent are one record, read across several pages.
    data = run(cli, ["permits", *AREA], Service(LAYERS))
    assert [row["reference"] for row in data["results"]] == ["AUTH147245.01.01", "AUTH140110.01.01"]
    mooring = data["results"][1]
    assert len(mooring["points"]) == 2 and mooring["purpose"] == "Coastal - mooring" and mooring["council_status"] == "Current"
    assert (mooring["commenced"], mooring["expires"], mooring["section_124_status"]) == ("2024-05-15", "2033-11-30", None)
    assert data["meta"]["total"] == 2 and data["meta"]["latest_data"].startswith("2026-12-29")

    # Names, addresses and free text are never asked for.
    service = Service(LAYERS)
    run(cli, ["permits", *AREA], service)
    asked = " ".join(params.get("outFields", "") for _, params in service.calls)
    assert not any(word in asked for word in ("HOLDERS", "ADDRESS", "NAME", "DESCRI", "*"))

    # Inland records the council files under "Coastal" are left out, and said to be.
    dam = run(cli, ["permits", "--bbox", "175.7,-38.1,175.8,-38.0"], Service(LAYERS))
    assert dam["results"] == [] and dam["meta"]["total"] == 0
    assert "no matching coastal record" in dam["meta"]["warnings"][0] and "Left out 1 map points" in str(dam["meta"]["warnings"])

    # No expiry stays unknown.
    marine = run(cli, ["permits", "--bbox", "175.3,-37.2,175.4,-37.1"], Service(LAYERS))["results"][0]
    assert marine["reference"] == "AUTH134911.05.01" and marine["expires"] is None

    # Purpose words are matched to the council's labels. Unknown words are an error that lists them.
    data = run(cli, ["permits", *AREA, "--purpose", "MOORING"], Service(LAYERS))
    assert len(data["results"]) == 1 and data["meta"]["purposes_matched"] == ["Coastal - mooring"]
    assert "Coastal - mooring" in run(cli, ["permits", *AREA, "--purpose", "zebra"], Service(LAYERS), 2)["error"]["message"]
    run(cli, ["permits", *AREA, "--purpose", "--"], Service(LAYERS), 2)

    # Paging says what is left, and refuses to run off the end.
    data = run(cli, ["permits", *AREA, "--limit", "1"], Service(LAYERS))
    assert len(data["results"]) == 1 and data["meta"]["next_offset"] == 1 and "Showing 1 of 2" in str(data["meta"]["warnings"])
    data = run(cli, ["permits", *AREA, "--offset", "1"], Service(LAYERS))
    assert data["results"][0]["reference"] == "AUTH140110.01.01" and data["meta"]["next_offset"] is None
    run(cli, ["permits", *AREA, "--offset", "2"], Service(LAYERS), 2)

    # Old application data must say so, and decided applications must be recognisable.
    data = run(cli, ["applications", *AREA], Service(LAYERS))
    assert {row["activity"] for row in data["results"]} == {"Occupation", "Disturbance"}
    assert data["results"][0]["permits_now_listed"] == ["AUTH147245.01.01"] and data["results"][0]["lodged"] == "2025-12-17"
    assert "lodged 2025-12-19" in data["meta"]["warnings"][0] and "may be decided" in str(data["meta"]["warnings"])
    data = run(cli, ["applications", "--bbox", "175.7,-38.1,175.8,-38.0"], Service(LAYERS))
    assert data["results"] == [] and "lodged 2025-12-19" in str(data["meta"]["warnings"])

    # References in every shape the council uses.
    for asked, found in (("auth 140110", "AUTH140110.01.01"), ("AUTH147245.01.01", "AUTH147245.01.01"),
                         ("app147245", "APP147245"), ("APP103960_01", "APP103960_01")):
        assert {row["reference"] for row in run(cli, ["record", asked], Service(LAYERS))["results"]} == {found}
    for bad in ("140110", "AUTH1", "APP14.01", "AUTH140110_01", "AUTH140110' OR '1'='1", "AUTH999999", "AUTH133674"):
        run(cli, ["record", bad], Service(LAYERS), 2)

    shape = run(cli, ["permits", *AREA, "--format", "geojson"], Service(LAYERS))
    assert shape["type"] == "FeatureCollection" and len(shape["features"][1]["geometry"]["coordinates"]) == 2
    labels = run(cli, ["purposes"], Service(LAYERS))["results"]
    assert {"command": "permits", "purpose": "Coastal - mooring"} in labels
    assert not any(row["purpose"] == "Horticulture/cropping" for row in labels)

    for bad in (["permits"], ["permits", *AREA, "--bbox", "175,-37,176,-36"], ["permits", "--near=-41.3,174.8"],
                ["permits", "--near=175.7,-36.8"], ["permits", "--near", "x"], ["permits", *AREA[:1], "--radius-km", "0"],
                ["permits", "--bbox", "175,-37,176,-36", "--radius-km", "2"], ["permits", *AREA, "--limit", "0"],
                ["permits", *AREA, "--purpose="], ["permits", *AREA, "--purp", "x"], []):
        run(cli, bad, Service(LAYERS), 2)

    # One odd record is counted and named. The rest still answer.
    for key, value in (("COMMENCEMENT_DATE", "soon"), ("STATUS", 7), ("AUTHORISATIONIRISID", None), ("geometry", None)):
        odd = deepcopy(LAYERS)
        record = next(f for f in odd[PERMITS]["features"] if f["attributes"]["AUTHORISATIONIRISID"] == "AUTH140110.01.01")
        if key == "geometry":
            record["geometry"] = {"x": "NaN", "y": "NaN"}
        else:
            record["attributes"][key] = value
        data = run(cli, ["permits", *AREA], Service(odd))
        assert len(data["results"]) == 2 and data["meta"]["skipped"][0]["record"] == record["attributes"]["OBJECTID"], data["meta"]
        assert "Partial answer. 1 of 4" in str(data["meta"]["warnings"])

    # A cut-off page, a repeated page and an ignored area filter are errors, never short answers.
    short = failures(cli, ["permits", *AREA], LAYERS)
    run(cli, ["permits", *AREA], Service(LAYERS, short), 6)

    def repeat(path, params, reply):
        return Service(LAYERS).answer(path, dict(params, resultOffset="0")) if "resultOffset" in params else reply
    run(cli, ["permits", *AREA], Service(LAYERS, repeat), 6)

    def everywhere(path, params, reply):
        return Service(LAYERS).answer(path, {k: v for k, v in params.items() if k != "geometry"}) if "geometry" in params else reply
    run(cli, ["permits", *AREA], Service(LAYERS, everywhere), 6)

    stale = deepcopy(LAYERS)
    stale[PERMITS]["info"]["editingInfo"] = {"dataLastEditDate": 1700000000000}
    assert "may be out of date" in str(run(cli, ["permits", *AREA], Service(stale))["meta"]["warnings"])
    del stale[PERMITS]["info"]["editingInfo"]
    data = run(cli, ["permits", *AREA], Service(stale))
    assert "latest_data" not in data["meta"] and "age is unknown" in str(data["meta"]["warnings"])
    assert abs(arcgis.distance_km((-36.8485, 174.7633), 174.7762, -41.2865) - 493.5) < 2


def regression():
    odd = deepcopy(LAYERS)
    record = next(f for f in odd[PERMITS]["features"] if f["attributes"]["AUTHORISATIONIRISID"] == "AUTH140110.01.01")
    def malformed(path, params, reply):
        if params.get("resultOffset") == "0":
            reply["features"][0]["geometry"] = [175, -36]
        return reply
    data = run(cli, ["permits", *AREA], Service(odd, malformed))
    assert len(data["results"]) == 2 and data["meta"]["skipped"]
    record["geometry"] = {"x": 175.71, "y": -36.835}
    record["attributes"]["AUTHORISATIONIRISID"] = "   "
    data = run(cli, ["permits", *AREA], Service(odd))
    assert len(data["results"]) == 2 and data["meta"]["skipped"]
    del odd[APPLICATIONS]["info"]["editingInfo"]
    data = run(cli, ["purposes"], Service(odd))
    assert "latest_data" not in data["meta"] and data["meta"]["warnings"]


if __name__ == "__main__":
    regression()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("source_behaviour")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
