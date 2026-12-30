#!/usr/bin/env python3
"""Offline spatial, completeness, date and network tests."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

INFO = dict(id=0, name=cli.LAYERS["creek"][1], geometryType="esriGeometryPolygon", maxRecordCount=2000,
            objectIdField="OBJECTID", editingInfo=dict(dataLastEditDate=1762937078363))
IDS = dict(objectIdFieldName="OBJECTID", objectIds=[14598])
POINT = ["creek", "--point", "153.04843", "-27.493258"]
BOX = ["creek", "--bbox", "153.048430,-27.493261,153.048433,-27.493258", "--format", "geojson"]
ROWS = dict(features=[dict(attributes=SAMPLE["features"][0]["properties"])])


def invoke(code, args=POINT, data=ROWS, index=IDS, info=INFO, now=datetime(2026, 12, 23)):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_json", side_effect=[info, index, deepcopy(data)]) as remote:
        clock.now.return_value = now.replace(tzinfo=timezone.utc)
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:300]
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and "153.04843" not in result["meta"]["source_url"]
    if code:
        assert result["error"]["code"] == code and not result["results"]
    elif result["meta"]["total"]:
        url = remote.call_args.args[0]
        assert "DESCRIPTION" in url
        assert "outSR=4326" in url and "esriSpatialRelIntersects" in url
        assert ("esriGeometryEnvelope" if "--bbox" in args else "esriGeometryPoint") in url
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"][0]["OVL2_CAT"] == "FHA_CK5"
    assert invoke(0)["meta"]["stale"]
    assert not invoke(0, now=datetime(2026, 1, 1))["meta"]["stale"]
    assert cli.category("river", "FHA_R2B") == "Brisbane River flood planning area 2b"
    assert cli.category("overland", "FHA_OFP") == "Overland flow flood planning area"
    invoke(0, ["creek", "--bbox", "153,-27.48,153.02,-27.46"])
    invoke(2, ["creek", "--bbox", "153,-27.48,153.02000001,-27.46"])
    invoke(2, ["creek", "--bbox", "153,-27.48,153.02,-27.45999999"])
    geo = invoke(0, BOX, SAMPLE)
    assert geo["type"] == "FeatureCollection" and geo["features"] == SAMPLE["features"]
    # A limited ArcGIS GeoJSON page reports truncation on the collection.
    invoke(6, BOX, dict(SAMPLE, properties={"exceededTransferLimit": True}))
    invoke(0, BOX, dict(SAMPLE, properties={"exceededTransferLimit": False}))
    for args in ([], ["unknown"], ["river"], ["creek", "--point", "-27", "153"],
                 ["creek", "--point", "nan", "-27"], POINT + BOX[1:],
                 ["river", "--bbox", "153,-27,153,-27.1"], ["river", "--bbox", "153,-27.1,153.1,-27"]):
        invoke(2, args=args)
    invoke(6, index=dict(IDS, objectIds=None))
    assert not invoke(0, index=dict(IDS, objectIds=None), data={"count": 0})["results"]
    for count in (1, False, None):
        invoke(6, index=dict(IDS, objectIds=None), data={"count": count})
    invoke(6, index=dict(IDS, objectIds=None), data={"count": 0, "next": "page2"})
    invoke(0, index=dict(IDS, objectIds=[], count=0))
    invoke(6, index=dict(IDS, count=0))
    many = list(range(1, 169))
    page = {"features": [{"attributes": dict(ROWS["features"][0]["attributes"], OBJECTID=i)} for i in many]}
    expanded = invoke(0, data=page, index=dict(IDS, objectIds=many))
    assert expanded["meta"]["category_counts"] == {"FHA_CK5": 168}
    assert expanded["meta"]["map_reference"] == "OM-006.2" and expanded["results"][0]["DESCRIPTION"] == "5"
    invoke(2, BOX, index=dict(IDS, objectIds=many))
    invoke(2, index=dict(IDS, objectIds=many), info=dict(INFO, maxRecordCount=100))
    invoke(2, index=dict(IDS, objectIds=list(range(1, 2002))))
    invoke(6, data=dict(ROWS, count=2))
    for layer, ref in (("river", "OM-006.1"), ("overland", "OM-006.3")):
        result = invoke(0, [layer, *POINT[1:]], index=dict(IDS, objectIds=[]),
                        info=dict(INFO, name=cli.LAYERS[layer][1]))
        assert result["meta"]["map_reference"] == ref
    pair = dict(IDS, objectIds=[14598, 42])
    for damaged in (None, {}, {"attributes": {"OBJECTID": 42}}):
        partial = invoke(0, data={"features": ROWS["features"] + [damaged]}, index=pair)
        assert partial["results"] == [ROWS["features"][0]["attributes"]]
        meta = partial["meta"]
        assert meta["skipped_count"] == 1 and meta["skipped_ids"] == [42] and "42" in meta["warning"]
        assert meta["total"] == 2 and meta["returned"] == 1 and meta["category_counts"] == {"FHA_CK5": 1}
    broken = deepcopy(SAMPLE["features"][0])
    broken["properties"]["OBJECTID"] = 42
    for conflicting_id in (14598, 777):
        broken["id"] = conflicting_id
        invoke(6, BOX, dict(SAMPLE, features=SAMPLE["features"] + [broken]), pair)
    broken["id"] = 42
    broken["geometry"] = None
    partial = invoke(0, BOX, dict(SAMPLE, features=SAMPLE["features"] + [broken]), pair)
    assert partial["features"] == SAMPLE["features"] and partial["meta"]["skipped_ids"] == [42]
    invoke(6, data={"features": ROWS["features"] * 2}, index=pair)
    invoke(6, index=dict(IDS, objectIds=[14598, 111]))
    invoke(6, index=dict(IDS, objectIds=[644]))
    invoke(6, index=dict(IDS, exceededTransferLimit=True))
    invoke(6, data=dict(ROWS, features=[]))
    invoke(6, data=dict(error={"code": 400}))
    invoke(6, now=datetime(2023, 7, 21))
    invoke(6, info=dict(INFO, name="Schools"))
    bad = deepcopy(SAMPLE)
    bad["features"][0]["geometry"]["coordinates"][0].pop()
    invoke(6, BOX, bad)
    for name in set(cli.FIELDS) - {"DESCRIPTION"}:
        bad = deepcopy(ROWS)
        del bad["features"][0]["attributes"][name]
        invoke(6, data=bad)
    extra = deepcopy(ROWS)
    attrs = extra["features"][0]["attributes"]
    attrs["DESCRIPTION"] = None
    assert invoke(0, data=extra)["results"][0]["DESCRIPTION"] is None
    attrs["DESCRIPTION"] = []
    invoke(6, data=extra)
    del attrs["DESCRIPTION"]
    assert invoke(0, data=extra)["results"][0]["OVL2_CAT"] == "FHA_CK5"
    bad = deepcopy(ROWS)
    bad["features"][0]["attributes"]["OVL2_DESC"] = "Creek/waterway flood planning area 1"
    invoke(6, data=bad)
    invoke(6, info=dict(INFO, editingInfo={}))
    invoke(6, BOX, dict(SAMPLE, crs={}))
    invoke(4, info=cli.nzfetch.Blocked("403"))
    invoke(5, data=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, index=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["spatial", "dates", "id_completeness", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


def check_empty():
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    for bad in ({"objectIds": []}, dict(empty, count=1), dict(empty, next="page2"), dict(empty, error={})):
        invoke(6, index=bad)
    for flags in (["--json"], []):
        args = [*POINT] + flags
        with patch.object(cli, "fetch_json", side_effect=[INFO, empty]), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    path = cli.ROOT + cli.LAYERS["river"][0] + "/FeatureServer/0/query"
    query = "geometry=152.1%2C-28.0&returnIdsOnly=true&f=json"
    url = path + "?" + query
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    dropped = path + "?" + query.partition("&")[2]
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    body = json.dumps(empty).encode()
    for marker in ({"next": None}, {"nextPage": "page2"}, {"resultPaginationToken": "page2"}):
        paged = json.dumps(dict(empty, **marker)).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(paged, "application/json", url)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)
    for final in (canonical, dropped, url.replace(path, path.rsplit("/", 1)[0]), url + "&offset=1"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        invoke(expected, info=error)
    check_redirects()
    check_empty()
    raise SystemExit(main())
