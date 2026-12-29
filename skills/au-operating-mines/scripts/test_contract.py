#!/usr/bin/env python3
"""Offline Australian mine layers and spatial contracts."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
LAYERS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def ids(layer):
    keys = [r["attributes"]["objectid"] for r in layer["features"]]
    return dict(objectIdFieldName="objectid", objectIds=keys)


def run(code, *args, responses=None, year=2026):
    if responses is None:
        responses = [value for layer in LAYERS for value in (ids(layer), layer)]
    out = io.StringIO()
    with patch.object(cli, "current_year", return_value=year), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=responses):
        actual = cli.main(list(args) + ([] if "--format" in args else ["--json"]))
    assert actual == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.ROOT and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    m = run(0)["meta"]
    assert m["total"] == m["returned"] == 6 and m["latest_data"] == "2025"
    assert not m["partial"] and m["paging_complete"]
    assert run(0, "--name", "ANTHILL")["results"][0]["state"] == "QLD"
    assert run(0, "--state", "nt")["results"][0]["name"] == "Nolans Bore"
    care = LAYERS[2]
    collection = run(0, "--status", "care", "--bbox", "150,-34,150.3,-33", "--format", "geojson",
                     responses=[ids(care), care])
    assert collection["type"] == "FeatureCollection"
    feature, = collection["features"]
    assert feature["properties"]["name"] == "Angus Place"
    assert feature["geometry"]["coordinates"] == [150.19901900000002, -33.349156999133065]
    for args in (["--name", "missing"], ["--status", "closed"], ["--state", "XX"],
                 ["--bbox", "151,-34,149,-33"], ["--bbox", "nan,-34,151,-33", "--format", "geojson"]):
        run(2, *args)
    first = LAYERS[0]
    for broken in ({"error": {}}, dict(first, exceededTransferLimit=True),
                   dict(first, spatialReference={"wkid": 4283}), dict(first, features=first["features"][:1]),
                   dict(first, features=first["features"][:1]*2)):
        run(6, responses=[ids(first), broken])
    broken = deepcopy(first)
    broken["features"][0]["geometry"]["x"] = None
    partial = run(0, "--status", "operating", responses=[ids(first), broken])
    assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["name"] == "Anthill"
    assert partial["results"][0]["name"] == "Onslow"
    run(6, "--status", "operating", "--name", "missing", responses=[ids(first), broken])
    # The live service answers an empty layer with a null ID list and no features.
    none = [dict(objectIdFieldName="objectid", objectIds=None), dict(first, features=[])]
    empty = run(0, "--name", "missing", responses=none * 3)
    assert empty["results"] == [] and empty["meta"]["citation"] is None
    assert "No mine points listed" in empty["meta"]["warning"]
    some = run(0, responses=[*none, ids(LAYERS[1]), LAYERS[1], ids(care), care])
    assert some["meta"]["total"] == 4 and some["meta"]["latest_data"] == "2025"
    from contract_test import assert_empty_text
    with patch.object(cli.nzfetch, "fetch_json", side_effect=none * 3):
        assert_empty_text(cli.main, [], "Mines on the ground are unknown")
    run(6, "--status", "operating", responses=[none[0], first])
    run(6, "--status", "operating", responses=[ids(first), none[1]])
    run(6, "--status", "operating", responses=[dict(objectIdFieldName="objectid"), none[1]])
    assert "two years" in run(0, year=2028)["meta"]["warning"]
    run(6, year=2024)
    run(4, responses=[{"error": {"code": 429, "message": "Rate limit exceeded"}}])
    run(4, responses=[cli.nzfetch.Blocked("403")])
    run(5, responses=[ids(first), cli.nzfetch.FetchError("timeout")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, responses=[limited])["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture layers, geometry and errors")
