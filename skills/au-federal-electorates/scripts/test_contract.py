#!/usr/bin/env python3
"""Exercise the fixed geographic edition, full count and spatial formats offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import POINT, check_fixture, sample
from contract_test import audit_skill


def invoke(argv, replies, expected=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json", side_effect=replies) as fetch:
        code = cli.main(argv if "--format" in argv else [*argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    if not code and "--bbox" in argv:
        assert "geometryType=esriGeometryEnvelope" in fetch.call_args.args[0]
    return data


def check_spatial():
    check_fixture()
    layer, count, attrs = [sample(k) for k in ("layer", "count", "sydney")]
    geo = [*POINT, "--format", "geojson"]
    shape = sample("shape")
    result = invoke(geo, [layer, count, shape])
    assert result["type"] == "FeatureCollection" and "results" not in result
    assert result["features"][0]["properties"]["area_sqkm"] == 44.69
    box = ["find", "--bbox", "151.2,-33.86,151.22,-33.85", "--format", "json"]
    assert invoke(box, [layer, count, attrs])["meta"]["paging_complete"]
    for args in (["--point", "nan", "0"], ["--point", "200", "0"], ["--point", "0", "91"],
                 ["--bbox", "1,2,1,3"], ["--bbox", "0,0,nan,1"], ["--format", "html"]):
        invoke(["find", *args], [], 2)
    invoke(POINT, [layer, {"count": 0}], 2)
    invoke(geo, [layer, {"count": 4}], 2)
    invoke(POINT, [dict(layer, name="Old edition")], 6)
    invoke(POINT, [layer, {"count": 2}, attrs], 6)
    invoke(POINT, [layer, count, dict(attrs, exceededTransferLimit=True)], 6)
    invoke(POINT, [layer, {"count": 2}, {"features": attrs["features"] * 2}], 6)
    del attrs["features"][0]["attributes"]["elect_div"]
    invoke(POINT, [layer, count, attrs], 6)
    invoke(geo, [layer, count, dict(shape, crs=None)], 6)
    shape["features"][0]["geometry"]["coordinates"][0][0].pop()
    invoke(geo, [layer, count, shape], 6)
    invoke(POINT, [{"error": {"code": 429}}], 4)
    invoke(POINT, [cli.nzfetch.Blocked("403")], 4)
    invoke(POINT, [layer, cli.nzfetch.FetchError("unavailable")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(geo, [limited], 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_spatial()
        report["checks"].append("Spatial filters, counts, edition, areas, polygons and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
