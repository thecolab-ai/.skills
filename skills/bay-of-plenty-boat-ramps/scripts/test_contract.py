#!/usr/bin/env python3
"""Offline regional ramp map tests."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
MAP = json.loads((SKILL / "tests/fixtures/ramps.json").read_text())
INDEX = dict(objectIdFieldName="OBJECTID", objectIds=[17, 27, 35, 59])
LAYER = dict(name="Boat Ramps", editingInfo=dict(dataLastEditDate=1796049041049))


def invoke(*args, page=MAP, index=INDEX, layer=LAYER):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[layer, index, page]), redirect_stdout(out):
        code = cli.main(list(args) + ([] if any(a == "--format" or a.startswith("--format=") for a in args) else ["--json"]))
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check():
    code, data = invoke()
    meta = data["meta"]
    assert code == 0 and meta["total"] == 4 and data["results"] == MAP["features"]
    assert meta["unnamed_in_layer"] == 1 and meta["latest_data"].startswith("2026-12-01T03:30")
    assert "stale" in meta["note"] and "BY-ND" in meta["licence"]
    closed, waka, private, blank = data["results"]
    assert invoke("--place", "Whakatāne")[1]["results"] == [waka]
    assert invoke("--place", "katikati")[1]["results"] == [private]
    for flags in [("--format", "json"), ("--format=json",)]:
        assert invoke("--place", "Katikati", *flags)[1]["results"] == [private]
        assert invoke("--place", "missing", *flags)[0] == 2
        assert invoke(*flags, index=cli.nzfetch.Blocked("challenge"))[0] == 4
    assert "Private" in private["properties"]["RampType"] and blank["properties"]["RampType"] is None
    code, geo = invoke("--bbox", "176.34,-38.18,176.35,-38.17", "--format", "geojson")
    assert code == 0 and geo["type"] == "FeatureCollection" and geo["features"] == [closed]
    assert closed["properties"]["RampType"] == "Boat Ramp (Closed)"
    assert invoke("--bbox", "176.4,-37.76,176.42,-37.75")[1]["results"] == [blank]
    for args in (("--place", " "), ("--place", "unknown"), ("--bbox", "0,0,1,1"),
                 ("--format", "geojson", "--bbox", "nan,0,180,90")):
        assert invoke(*args)[0] == 2
    for page in (dict(MAP, features=[]), dict(MAP, properties={"exceededTransferLimit": True}),
                 dict(MAP, crs={}), {"error": {}}, dict(MAP, features=MAP["features"][:3]),
                 dict(MAP, features=[closed, waka, private, private])):
        assert invoke("--place", "Katikati", page=page)[0] == 6
    for value in (None, 42, 4000000000000):
        assert invoke(layer=dict(LAYER, editingInfo=dict(dataLastEditDate=value)))[0] == 6
    bad = deepcopy(MAP)
    bad["features"][0]["properties"]["RampType"] = None
    assert invoke(page=bad)[0] == 6
    del bad["features"][0]["properties"]["RampType"]
    assert invoke(page=bad)[0] == 6
    assert invoke(index=cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(page=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(page=cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(SKILL))
