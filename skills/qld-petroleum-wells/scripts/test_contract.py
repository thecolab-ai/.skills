#!/usr/bin/env python3
"""Offline well map checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSG, PET = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
BOX = ["--bbox", "148,-27,150,-21"]


def ids(*values):
    return dict(objectIdFieldName="objectid", objectIds=list(values) or None)


def run(code, *args, responses=None):
    if responses is None:
        responses = [ids(1491, 2626, 2627), CSG, ids(1), PET]
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json", side_effect=responses) as fetch:
        actual = cli.main(list(args) + ([] if "--format" in args else ["--json"]))
    assert actual == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.ROOT and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    elif "--bbox" in args:
        assert all("esriSpatialRelIntersects" in r.args[0] and "inSR=4326" in r.args[0] for r in fetch.call_args_list)
    return data


def fixtures():
    data = run(0, *BOX)
    m = data["meta"]
    assert m["returned"] == m["total"] == 4 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == "1989-08-24"
    first, last = data["results"][0], data["results"][-1]
    assert first["well"] == 1503 and first["status"] == "PLUGGED AND ABANDONED"
    assert first["total_depth_driller_m"] == 529 and first["total_depth_logger_m"] is None
    assert last["well"] == 1 and last["rig_release_date"] == "1970-03-24"
    geo = run(0, "--well", "BH000001", "--format", "geojson", responses=[ids(), ids(1), PET])
    feature, = geo["features"]
    assert feature["geometry"] == last["geometry"] and feature["properties"]["total_depth_driller_m"] == 3051.4
    with patch.object(cli, "PAGE", 2):
        pages = [ids(1491, 2626, 2627), dict(CSG, features=CSG["features"][:2]),
                 dict(CSG, features=CSG["features"][2:]), ids()]
        assert run(0, *BOX, responses=pages)["meta"]["returned"] == 3
        run(6, *BOX, responses=pages[:2]+[dict(CSG, features=[])])
    bad = deepcopy(CSG)
    bad["features"][0]["properties"]["bore_type"] = "Other"
    bad["features"][1]["geometry"]["coordinates"].pop()
    props = bad["features"][2]["properties"]
    props["total_depth_driller"] = -2
    props["rig_release_date"] = 4102444800000
    del props["status"]
    partial = run(0, *BOX, responses=[ids(1491, 2626, 2627), bad, ids()])
    assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["well"] == 1503
    assert partial["results"][0]["geometry"] is None
    assert partial["results"][1]["unknown"] == ["status", "total_depth_driller_m", "rig_release_date"]
    assert partial["results"][1]["rig_release_date"] is None
    run(6, "--well", "2", responses=[ids(), ids(1), PET])
    for args in ([], ["--well", "abc"], ["--well", "1 or 1=1"], ["--bbox", "nan,-21,140,-20"]):
        run(2, *args)
    run(2, "--well", "89999", responses=[ids(), ids()])
    run(2, *BOX, responses=[ids(*range(201))])
    for bad in ({}, {"error": {}}, ids(1, 1), dict(ids(), exceededTransferLimit=True)):
        run(6, *BOX, responses=[bad])
    run(4, *BOX, responses=[cli.nzfetch.Blocked("403")])
    run(5, *BOX, responses=[cli.nzfetch.FetchError("timeout")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, *BOX, responses=[limited])["error"]["retry_after"] == "60"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture well layers, paging, dates and errors")
