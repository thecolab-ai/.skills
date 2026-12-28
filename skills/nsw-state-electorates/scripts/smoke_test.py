#!/usr/bin/env python3
"""Exercise the ID and GeoJSON queries for the district layer."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
IDS = {"objectIdFieldName": "OBJECTID", "objectIds": [37, 1346]}
BOX = ["--bbox", "151.18,-33.90,151.23,-33.84"]
POINT = ["--point", "151.215,-33.857"]


def fixtures():
    def check(code, args=BOX, page=SAMPLE, ids=IDS):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[ids, page]) as fetch:
            data = cli.lookup(args)
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        if not code:
            assert fetch.call_count == 2 and "returnIdsOnly=true" in fetch.call_args_list[0].args[0]
            assert "outSR=4326" in fetch.call_args_list[1].args[0]
        return data

    data = check(0)
    assert not data["meta"]["partial"] and data["meta"]["latest_data"] == "2025-11-21T13:10:09Z"
    assert [r["district"] for r in data["results"]] == ["NORTH SHORE", "SYDNEY"]
    sample = deepcopy(SAMPLE)
    part = [[[151, -34], [152, -34], [151, -33], [151, -34]]]
    sample["features"][0]["geometry"] = {"type": "MultiPolygon", "coordinates": [part]}
    sample["features"][1]["geometry"] = {"type": "Polygon", "coordinates": deepcopy(part)}
    geo = BOX + ["--format", "geojson"]
    assert check(0, geo, sample)["features"][1]["properties"] == data["results"][1]
    part[0].pop()
    assert check(0, geo, sample)["meta"]["skipped_count"] == 1
    check(6, page=dict(SAMPLE, exceededTransferLimit=True))
    fewer = dict(SAMPLE, features=SAMPLE["features"][:1])
    assert not check(0, page=fewer)["meta"]["paging_complete"]
    dup = dict(SAMPLE, features=SAMPLE["features"] + fewer["features"])
    assert check(0, page=dup)["meta"]["skipped_count"] == 2
    for field, value in (("OBJECTID", 5), ("LASTUPDATE", 0), ("LASTUPDATE", 32503680000000),
                         ("DISTRICTNAME", ""), ("DISTRICTNAME", "�")):
        bad = deepcopy(SAMPLE)
        bad["features"][0]["properties"][field] = value
        assert check(0, page=bad)["meta"]["partial"]
    for args in ([], POINT + BOX, ["--point", "nan,0"], ["--point", "181,-33"], ["--bbox", "2,3,1,5"]):
        check(2, args)
    empty = dict(SAMPLE, features=[])
    data = check(0, page=empty, ids=dict(IDS, objectIds=None))
    assert data["results"] == [] and data["meta"]["paging_complete"] and "district unknown" in data["meta"]["notice"]
    assert check(0, geo, empty, dict(IDS, objectIds=[]))["features"] == []
    check(6, page=dict(empty, exceededTransferLimit=True), ids=dict(IDS, objectIds=[]))
    check(6, page=empty)
    check(6, ids={"error": {"code": 400}})
    check(6, page=dict(SAMPLE, crs="EPSG:3857"))
    check(4, ids={"error": {"code": 429, "message": "Rate limit exceeded"}})
    check(4, ids=cli.nzfetch.Blocked("403"))
    check(5, page=cli.nzfetch.FetchError("timeout"))
    assert check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: locations, paging, geometry, dates and network failures")
    data = cli.lookup(POINT)
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not data["meta"]["partial"] and data["results"]
    print("[PASS] live", data["meta"]["returned"], data["meta"]["latest_data"])
