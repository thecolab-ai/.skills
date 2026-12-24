#!/usr/bin/env python3
"""Offline offshore titles checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
TITLES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
BOX = ["--bbox", "147,-24,151,-23"]


def ids(*values):
    return dict(objectIdFieldName="OBJECTID", objectIds=list(values) or None)


def run(code, *args, responses=None):
    if responses is None:
        responses = [ids(13186, 13195, 13430), TITLES]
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
    assert m["returned"] == m["total"] == 3 and m["paging_complete"] and not m["partial"]
    first, second, third = data["results"]
    assert first["initial_grant"] == "1974-12-23" and first["last_renewal"] == "2018-10-26"
    assert first["expiry"] is first["expiry_before_retrieval_date"] is None
    assert second["title_status"] == "Pending Application" and second["expiry"] == "2026-05-16"
    assert third["area_km2"] == 8467.23 and m["latest_data"] == "2024-08-21"
    geo = run(0, "--title", " vic/l11 ", "--format", "geojson")
    feature, = geo["features"]
    assert feature["geometry"] == first["geometry"] and feature["properties"]["neats_url"].endswith("VIC%2fL11")
    assert run(0, "--basin", "carnarvon")["meta"]["returned"] == 2
    features = TITLES["features"]
    manifest = ids(13186, 13195, 13430)
    with patch.object(cli, "PAGE", 2):
        pages = [manifest, dict(TITLES, features=features[:2]), dict(TITLES, features=features[2:])]
        assert run(0, responses=pages)["meta"]["returned"] == 3
        pages[-1] = dict(TITLES, features=[])
        m = run(0, responses=pages)["meta"]
        assert m["partial"] and not m["paging_complete"] and m["skipped"][0]["objectid"] == 13430
    dup = dict(TITLES, features=features+[features[0]])
    m = run(0, responses=[manifest, dup])["meta"]
    assert m["partial"] and m["returned"] == 2 and m["skipped_count"] == 1
    bad = deepcopy(TITLES)
    a, b, c = bad["features"]
    del a["properties"]["Title"]
    b["properties"].update(ExpiryDate=0, TitleHold=" ", NEATS_Links="https://invalid.example/")
    c["geometry"]["coordinates"][0].pop()
    c["properties"].update(GrantDate="bad", AreaKM2=-2)
    partial = run(0, responses=[manifest, bad])
    assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["objectid"] == 13186
    b, c = partial["results"]
    assert b["expiry_before_retrieval_date"] and b["neats_url"] is b["holders"] is None
    assert c["geometry"] is c["initial_grant"] is c["area_km2"] is None
    run(2, "--title", "VIC/L1")
    run(2, "--basin", "unknown")
    run(2, "--title", " ")
    run(2, "--bbox", "nan,-21,140,-20")
    run(2, *BOX, responses=[ids()])
    run(6, responses=[ids()])
    for bad in ({}, {"error": {}}, ids(1, 1), dict(ids(), exceededTransferLimit=True)):
        run(6, *BOX, responses=[bad])
    run(4, *BOX, responses=[cli.nzfetch.Blocked("403")])
    run(5, *BOX, responses=[cli.nzfetch.FetchError("timeout")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, *BOX, responses=[limited])["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture titles, renewals, paging, dates and errors")
