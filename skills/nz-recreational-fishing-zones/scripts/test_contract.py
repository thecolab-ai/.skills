#!/usr/bin/env python3
"""Offline tests on recorded DOC and council areas, then the repository contract."""
from datetime import datetime
from pathlib import Path
import sys
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LAYERS = fixture("layers.json")
GULF, MOTITI, CORNERS = LAYERS
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
NOISES = ("at", "--lat", "-36.69", "--lon", "174.98")
REEF = ("at", "--lat", "-37.54", "--lon", "176.43")
WELLINGTON = ("at", "--lat", "-41.3", "--lon", "174.8")


def select(path, features, query):
    """What each map holds at the test points. A distance search at The Noises also finds Tiritiri."""
    if "geometry" not in query:
        return features
    assert query["geometryType"] == "esriGeometryPoint" and query["inSR"] == "4326"
    inside = {"174.98,-36.69": "The Noises", "176.43,-37.54": "Otaiti"}.get(query["geometry"], "nowhere")
    names = [inside] + (["Tiritiri"] if "distance" in query and inside == "The Noises" else [])
    return [f for f in features if any(name in str(f["attributes"]) for name in names)]


def service():
    return Service(LAYERS, select)


def check():
    code, data = invoke(cli.main, service(), *NOISES)
    assert code == 0 and len(data["results"]) == 1
    row = data["results"][0]
    assert (row["name"], row["kind"], row["area_id"], row["relation"], row["start_date"], row["end_date"]) == (
        "The Noises High Protection Area", "high protection area", "NaPALIS 4703149", "inside", "2025-10-25", None)
    assert row["rules_url"] == cli.DOC_RULES and row["publisher"] == cli.PUBLISHER
    assert [source["checked"] for source in data["meta"]["sources"]] == [True, True]
    sent = service()
    invoke(cli.main, sent, *NOISES)
    assert all("geometry" in query for path, query in sent.calls
               if path.endswith("/query") and "returnCountOnly" not in query)

    near = invoke(cli.main, service(), *NOISES, "--within", "5000")[1]["results"]
    assert [row["relation"] for row in near] == ["inside", "nearby", "nearby"]
    reef = invoke(cli.main, service(), *REEF)[1]["results"][0]
    assert reef["area_id"] == "MPA1" and reef["kind"] == cli.MOTITI and reef["rules_url"] == cli.MOTITI_RULES

    # Nothing there is an answer, but never a permission.
    code, data = invoke(cli.main, service(), *WELLINGTON)
    assert code == 0 and data["results"] == [] and not data["meta"]["partial"]
    assert "nothing here says fishing is allowed" in data["meta"]["warnings"][-1]

    # One map failing leaves the other's answer, marked partial and naming the gap.
    for broken, name in ((GULF, "Hauraki Gulf"), (MOTITI, "Motiti")):
        for reply in (arcgis.nzfetch.Blocked("HTTP 403"), arcgis.nzfetch.FetchError("timed out"), {"error": {"code": 400}}):
            half = service()
            half.override = lambda path, query: reply if broken in path else None
            assert invoke(cli.main, half, *WELLINGTON)[0] in (4, 5, 6)
            assert invoke(cli.main, half, "areas", "--name", "zzzz")[0] in (4, 5, 6)
            code, data = invoke(cli.main, half, "areas")
            assert code == 0 and data["results"] and data["meta"]["partial"], data
            assert data["meta"]["warnings"][0].startswith(f"{name} areas were NOT checked")
            code, shown = invoke(cli.main, half, "areas", json_output=False)
            assert "PARTIAL ANSWER" in shown and "(NOT CHECKED)" in shown
    # An emptied map is a gap too, not an all-clear.
    emptied = service()
    emptied.layers[GULF]["features"] = []
    assert invoke(cli.main, emptied, *WELLINGTON)[0] == 6

    every = invoke(cli.main, service(), "areas")[1]
    assert every["meta"]["returned"] == sum(len(LAYERS[key]["features"]) for key in (GULF, MOTITI))
    assert {row["kind"] for row in invoke(cli.main, service(), "areas", "--kind", "seafloor")[1]["results"]} == {"seafloor protection area"}
    assert len(invoke(cli.main, service(), "areas", "--kind", "motiti")[1]["results"]) == 3
    assert len(invoke(cli.main, service(), "areas", "--name", "mokohinau")[1]["results"]) == 2  # no macron needed
    code, data = invoke(cli.main, service(), "areas", "--name", "Poor Knights")
    assert code == 0 and data["results"] == []
    assert invoke(cli.main, service(), "areas", "--kind", "reserve")[0] == 2

    corners = invoke(cli.main, service(), "points", "--area", "mpa1")[1]["results"]
    assert [row["point"] for row in corners] == [1, 2, 3, 4, 5, 6]  # published out of order
    assert corners[0]["lat"] == -37.52420631 and corners[0]["lon"] == 176.41649222
    assert len(invoke(cli.main, service(), "points")[1]["results"]) == 18
    assert invoke(cli.main, service(), "points", "--area", "MPA9")[0] == 2

    odd = service()
    odd.layers[GULF]["features"][0]["attributes"]["Name"] = None
    code, data = invoke(cli.main, odd, "areas")
    assert code == 0 and data["meta"]["skipped"] == 1 and data["meta"]["partial"]
    # An odd area nearby does not hide the one that covers the point, and a missing date is no reason to drop a zone.
    beside = Service(LAYERS, lambda path, features, query: [f for f in features if "geometry" not in query
                     or "The Noises" in str(f["attributes"]) or ("distance" in query and f["attributes"].get("NaPALIS_ID") == 1)])
    noises = next(f["attributes"] for f in beside.layers[GULF]["features"] if "The Noises" in str(f["attributes"]))
    other = next(f["attributes"] for f in beside.layers[GULF]["features"] if f["attributes"] is not noises)
    noises["Start_Date"] = None
    other.update(Name=None, NaPALIS_ID=1)
    code, data = invoke(cli.main, beside, *NOISES, "--within", "5000")
    assert [(row["relation"], row["start_date"]) for row in data["results"]] == [("inside", None)]
    assert data["meta"]["skipped"] == 1 and all(source["checked"] for source in data["meta"]["sources"])
    ended = service()
    ended.layers[GULF]["features"][0]["attributes"].update(End_Date=1800000000000, Section="S99_NEW")
    row = next(row for row in invoke(cli.main, ended, "areas")[1]["results"] if row["end_date"])
    assert row["end_date"] == "2027-01-15" and row["kind"] == "S99_NEW"

    for lat, lon in (("174.98", "-36.69"), ("-36.69", "nan")):
        assert invoke(cli.main, service(), "at", "--lat", lat, "--lon", lon)[0] == 2
    for args in (NOISES, ("areas",), ("points",)):
        check_failures(cli.main, service(), *args)


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
