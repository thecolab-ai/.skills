#!/usr/bin/env python3
"""Test ArcGIS paging, layer selection and invalid inputs offline."""
from copy import deepcopy
import json
from pathlib import Path

import cli
from contract_test import audit_skill
from smoke_test import LOCAL, fixtures, replies, run


def check():
    fixtures()
    assert cli.normal("Rathbone’s Bridge – Ōngaonga") == cli.normal("RATHBONE'S  BRIDGE-ONGAONGA")
    state = run(["50max-state", "--query", "Fox River"])
    assert state["results"][0]["BSN"] == "6343" and state["meta"]["latest_data"].startswith("2026-12-08")
    geo = run(["hpmv-local", "--bbox", "176.17,-38.52,176.18,-38.51", "--format", "geojson"])
    feature, = geo["features"]
    assert feature["geometry"]["coordinates"][0] > 176 and feature["properties"]["island"] == "North Island"
    for args in (["--query", "  "], ["--query", "not a bridge"], ["--bbox", "nan,0,1,1"],
                 ["--bbox", "174,-41,175,-40"], []):
        assert run(["50max-local", *args])["error"]["code"] == 2
    assert run(["made-up"], [])["error"]["code"] == 2
    base = replies("50max-local")
    damaged = deepcopy(base)
    damaged[2]["features"][0]["properties"]["name"] = ""
    for flags in ([], ["--format", "geojson"]):
        result = run(LOCAL + flags, damaged)
        assert result["meta"]["skipped_ids"] == [1] and result["meta"]["pages_read"] == 2
        assert result["meta"]["source_count"] == 2 and result["meta"]["returned"] == 1
        assert "Partial" in result["meta"]["warning"]
    miss = run(["50max-local", "--query", "missing"], damaged)
    assert miss["error"]["code"] == 6 and "Partial" in miss["error"]["message"]
    outside = run(["50max-local", "--bbox", "174,-41,175,-40"], damaged)
    assert outside["error"]["code"] == 6 and not outside["results"]
    damaged[3]["features"][0]["geometry"] = None
    assert run(LOCAL, damaged)["error"]["code"] == 6
    for name in ("stale", "missing", "extra", "removed", "empty", "wrong", "duplicate", "reordered", "late"):
        data = deepcopy(base)
        layer, index, first, last = data
        props = first["features"][0]["properties"]
        if name == "stale":
            layer["editingInfo"]["dataLastEditDate"] -= 120 * 86400000
            result = run(LOCAL, data)
            assert result["results"] and "90 days" in result["meta"]["warning"]
            continue
        elif name == "missing":
            del props["RCA"]
        elif name == "extra":
            last["properties"]["exceededTransferLimit"] = True
        elif name == "removed":
            props["removed"] = "yes"
        elif name == "empty":
            index["objectIds"] = []
            result = run(LOCAL, data[:2])
            assert "error" not in result and result["results"] == []
            assert "Crossing permission unknown" in result["meta"]["warning"]
            continue
        elif name == "wrong":
            first["crs"]["properties"]["name"] = "EPSG:2193"
        elif name == "duplicate":
            last["features"] = first["features"]
        elif name == "reordered":
            first["features"], last["features"] = last["features"], first["features"]
        elif name == "late":
            last["features"] = []
        if name in ("missing", "removed"):
            assert run(LOCAL, data)["meta"]["skipped_ids"] == [1]
            continue
        error = run(LOCAL, data)
        assert error["error"]["code"] == 6 and not error["results"], name
    assert run(LOCAL, [cli.nzfetch.Blocked("403")])["error"]["code"] == 4
    assert run(LOCAL, [*base[:-1], cli.nzfetch.FetchError("timeout")])["error"]["code"] == 5
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(LOCAL, [limited])["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture bridge filters, reordered and incomplete pages, dates and errors")
