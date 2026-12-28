#!/usr/bin/env python3
"""Offline spatial, completeness, date and network tests."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

INFO = dict(id=2, name=cli.NAME, geometryType="esriGeometryPolygon", maxRecordCount=2000)
IDS = dict(objectIdFieldName="OBJECTID", objectIds=[32416])
POINT = ["--point", "151.17795", "-33.88805"]
BOX = ["--bbox", "151.17795,-33.88805,151.17805,-33.88795", "--format", "geojson"]
ROWS = dict(features=[dict(attributes=SAMPLE["features"][0]["properties"])])


def invoke(code, args=POINT, data=ROWS, index=IDS, info=INFO, now=datetime(2026, 12, 23), count=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=[info, index, deepcopy(data), count or {}]) as remote:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:300]
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and "151.17795" not in result["meta"]["source_url"]
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        assert remote.call_count == (4 if count else 3)
        url = remote.call_args_list[2].args[0]
        assert "outSR=4326" in url and "esriSpatialRelIntersects" in url
        assert ("esriGeometryEnvelope" if "--bbox" in args else "esriGeometryPoint") in url
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"][0]["LAY_CLASS"] == "Mixed Use"
    assert not invoke(0)["meta"]["stale"]
    assert invoke(0, now=datetime(2028, 1, 1))["meta"]["stale"]
    geo = invoke(0, BOX, SAMPLE)
    assert geo["type"] == "FeatureCollection" and geo["features"] == SAMPLE["features"]
    # State policies can overlap council zones without naming a council.
    mixed = deepcopy(SAMPLE)
    for oid, council in [(338740, ""), (338820, None), (338821, "  ")]:
        feature = deepcopy(mixed["features"][0])
        feature["id"] = oid
        feature["properties"].update(OBJECTID=oid, LGA_NAME=council, EPI_TYPE="SEPP")
        mixed["features"].append(feature)
    index = dict(IDS, objectIds=[f["id"] for f in mixed["features"]])
    data = dict(features=[dict(attributes=f["properties"]) for f in mixed["features"]])
    rows = invoke(0, BOX[:2], data, index)["results"]
    assert [r["LGA_NAME"] for r in rows] == [SAMPLE["features"][0]["properties"]["LGA_NAME"], None, None, None]
    features = invoke(0, BOX, mixed, index)["features"]
    assert [f["properties"] for f in features] == rows
    data["features"][1]["attributes"]["LGA_NAME"] = 123
    invoke(6, BOX[:2], data, index)
    # Lord Howe Island lies east of mainland NSW. Check inputs and returned rings.
    invoke(0, ["--point", "159.082", "-31.555"])
    island_box = ["--bbox", "159.081,-31.556,159.083,-31.554", "--format", "geojson"]
    island = deepcopy(SAMPLE)
    island["features"][0]["geometry"]["coordinates"] = [[
        [159.081, -31.556], [159.083, -31.556], [159.082, -31.554], [159.081, -31.556]
    ]]
    invoke(0, island_box, island)
    island["features"][0]["geometry"]["coordinates"][0][1][0] = 160
    invoke(6, island_box, island)
    invoke(2, ["--point", "160", "-31.555"])
    invoke(2, ["--bbox", "159.081,-31.556,160,-31.554"])
    for args in ([], ["unknown"], ["--point", "-33", "151"],
                 ["--point", "nan", "-28"], POINT + BOX, ["--bbox", "151,-32,151,-33"]):
        invoke(2, args=args)
    for ids in (None, []):
        for args in (POINT, BOX):
            empty = invoke(0, args, dict(features=[]), dict(IDS, objectIds=ids), count={"count": 0})
            assert empty["features" if args is BOX else "results"] == [] and empty["meta"]["total"] == 0
            assert "zone unknown" in empty["meta"]["warning"]
            for unproven in ({}, {"count": 2}, {"count": None}, {"count": False}, {"count": 0, "error": {"code": 500}}):
                invoke(6, args, dict(features=[]), dict(IDS, objectIds=ids), count=unproven)
        invoke(6, index=dict(IDS, objectIds=ids))
        invoke(6, data=dict(features=None), index=dict(IDS, objectIds=ids))
        invoke(6, index=dict(IDS, objectIds=ids, exceededTransferLimit=True))
        invoke(6, index=dict(IDS, objectIds=ids, error={"code": 500}))
    invoke(2, index=dict(IDS, objectIds=list(range(1, 52))))
    invoke(6, index=dict(IDS, objectIds=[32416, 111]))
    invoke(6, index=dict(IDS, objectIds=[644]))
    invoke(6, index=dict(IDS, exceededTransferLimit=True))
    invoke(6, data=dict(ROWS, features=[]))
    invoke(6, data=dict(error={"code": 400}))
    invoke(6, now=datetime(2023, 7, 21))
    invoke(6, info=dict(INFO, name="Schools"))
    bad = deepcopy(SAMPLE)
    bad["features"][0]["geometry"]["coordinates"][0].pop()
    invoke(6, BOX, bad)
    for name in ("SYM_CODE", "LAY_CLASS", "LGA_NAME", "CURRENCY_DATE", "EPI_NAME", "PUBLISHED_DATE", "OBJECTID"):
        bad = deepcopy(ROWS)
        del bad["features"][0]["attributes"][name]
        invoke(6, data=bad)
    bad = deepcopy(ROWS)
    bad["features"][0]["attributes"]["CURRENCY_DATE"] = None
    invoke(6, data=bad)
    bad["features"][0]["attributes"]["CURRENCY_DATE"] = 1754611200000
    assert invoke(0, data=bad)["meta"]["stale"]
    invoke(4, info={"error": {"code": 429, "message": "Rate limit exceeded"}})
    invoke(4, info=cli.nzfetch.Blocked("403"))
    invoke(5, data=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, index=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["spatial", "dates", "id_completeness", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
