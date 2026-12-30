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

INFO = dict(id=229, name=cli.NAME, geometryType="esriGeometryPolygon", maxRecordCount=2000)
IDS = dict(objectIdFieldName="OBJECTID", objectIds=[130430])
POINT = ["--point", "151.22061", "-33.81767"]
BOX = ["--bbox", "151.22061,-33.81767,151.22064,-33.81763", "--format", "geojson"]
ROWS = dict(features=[dict(attributes=SAMPLE["features"][0]["properties"])])


def invoke(code, args=POINT, data=ROWS, index=IDS, info=INFO, now=datetime(2026, 12, 23)):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "read_json", side_effect=[info, index, deepcopy(data)]) as remote:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:300]
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and "151.22061" not in result["meta"]["source_url"]
    if code:
        assert result["error"]["code"] == code and not result["results"]
    elif not result["meta"]["total"]:
        assert remote.call_count == 2 and "Coverage and category unknown" in result["meta"]["warning"]
    else:
        url = remote.call_args.args[0]
        assert "outSR=4326" in url and "esriSpatialRelIntersects" in url
        assert ("esriGeometryEnvelope" if "--bbox" in args else "esriGeometryPoint") in url
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    conflicting = b'{"objectIdFieldName":"OBJECTID","objectIds":[130430],"objectIds":null}'

    def conflicting_reply(url, **kw):
        if "/query?" not in url:
            return json.dumps(INFO).encode(), "application/json", url
        return conflicting, "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=conflicting_reply):
        result = cli.lookup(POINT)
    assert result.get("error", {}).get("code") == 6 and not result["results"]

    fixtures()
    assert invoke(0)["results"][0]["d_Category"] == "Vegetation Buffer"
    assert invoke(0)["meta"]["stale"]
    assert not invoke(0, now=datetime(2023, 10, 1))["meta"]["stale"]
    geo = invoke(0, BOX, SAMPLE)
    assert geo["type"] == "FeatureCollection" and geo["features"] == SAMPLE["features"]
    for args in ([], ["unknown"], ["--point", "-33", "151"],
                 ["--point", "nan", "-28"], POINT + BOX, ["--bbox", "151,-32,151,-33"]):
        invoke(2, args=args)
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    assert invoke(0, index=empty)["results"] == []

    def reply(url, **kw):
        if "/query?" not in url:
            return json.dumps(INFO).encode(), "application/json", url
        return json.dumps(empty).encode(), "application/json", url.replace("%2C", "%2c").replace("geometry=", key)

    for key, code in (("geometry=", 0), ("changed=", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            result = cli.lookup(POINT)
        assert result.get("error", {}).get("code", 0) == code and not result["results"]
    assert invoke(0, BOX, index=empty)["features"] == []
    for bad in ({}, dict(IDS, objectIds=[]), dict(empty, next="more"), dict(empty, error={})):
        invoke(6, index=bad)
    invoke(2, index=dict(IDS, objectIds=list(range(1, 52))))
    invoke(6, index=dict(IDS, objectIds=[130430, 111]))
    invoke(6, index=dict(IDS, objectIds=[644]))
    invoke(6, index=dict(IDS, exceededTransferLimit=True))
    invoke(6, data=dict(ROWS, features=[]))
    invoke(6, data=dict(error={"code": 400}))
    invoke(6, now=datetime(2023, 7, 21))
    invoke(6, info=dict(INFO, name="Schools"))
    bad = deepcopy(SAMPLE)
    bad["features"][0]["geometry"]["coordinates"][0].pop()
    invoke(6, BOX, bad)
    pair = dict(IDS, objectIds=[130431, 130430])
    damaged = bad["features"][0]
    damaged["id"] = damaged["properties"]["OBJECTID"] = 130431
    mixed = dict(SAMPLE, features=[SAMPLE["features"][0], damaged])
    part = invoke(0, BOX, mixed, pair)
    assert part["features"] == SAMPLE["features"]
    assert part["meta"]["skipped"] == ["OBJECTID 130431"] and part["meta"]["partial"]
    # A conflicting GeoJSON ID invalidates the association with the ID list.
    for wrong in (130430, 999):
        conflict = dict(mixed, features=[mixed["features"][0], dict(damaged, id=wrong)])
        invoke(6, BOX, conflict, pair)
    invoke(6, BOX, dict(mixed, features=[mixed["features"][0], dict(id=130430)]), pair)
    valid = ROWS["features"][0]
    attrs = dict(valid["attributes"], OBJECTID=130431)
    for broken in (None, {}, dict(attributes=dict(attrs, OBJECTID=None)),
                   dict(attributes=dict(attrs, Category=4)), dict(attributes=dict(attrs, LastUpdate=10**30)),
                   dict(attributes=dict(attrs, LastUpdate=None))):
        part = invoke(0, data=dict(features=[broken, valid]), index=pair)
        m = part["meta"]
        assert part["results"] == [valid["attributes"]] and m["partial"] and "Partial" in m["warning"]
        assert m["skipped_count"] == 1 and m["skipped"] == ["OBJECTID 130431"]
        assert m["total"] == 2 and m["returned"] == 1 and m["latest_data"] == "2023-08-15"
    invoke(6, data=dict(features=[valid, valid]), index=pair)
    invoke(6, data=dict(features=[valid, dict(attributes=dict(attrs, OBJECTID=999))]), index=pair)
    buffer = dict(value="0", label="Vegetation Buffer", symbol=dict(color=[255, 255, 115, 255]))
    renderer = dict(field1="Category", uniqueValueInfos=[buffer, None, dict(buffer, value="2")])
    info = dict(INFO, drawingInfo=dict(renderer=renderer))
    assert invoke(0, info=info)["meta"]["legend_rgba"] == {"Vegetation Buffer": [255, 255, 115, 255]}
    renderer["uniqueValueInfos"].append(dict(buffer, symbol=dict(color=[0, 0, 0, 255])))
    assert not invoke(0, info=info)["meta"]["legend_rgba"]
    renderer["uniqueValueInfos"].pop()
    renderer["field1"] = "Guideline"
    assert not invoke(0, info=info)["meta"]["legend_rgba"]
    for name in ("Category", "d_Category", "LastUpdate", "OBJECTID"):
        bad = deepcopy(ROWS)
        del bad["features"][0]["attributes"][name]
        invoke(6, data=bad)
    invoke(4, info=cli.nzfetch.Blocked("403"))
    invoke(5, data=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, index=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["spatial", "dates", "id_completeness", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        invoke(expected, info=error)
    raise SystemExit(main())
