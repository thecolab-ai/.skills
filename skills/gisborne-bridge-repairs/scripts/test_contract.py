#!/usr/bin/env python3
"""Offline council map checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
import smoke_test
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
MAP = json.loads((SKILL / "tests/fixtures/map.json").read_text())
INDEX = dict(objectIdFieldName="objectid", objectIds=[514, 535, 565])


def invoke(*args, page=MAP, index=INDEX):
    out = io.StringIO()
    with patch.object(cli, "fetch_json", side_effect=[index, page]), redirect_stdout(out):
        code = cli.main(list(args) + ([] if "--format" in args else ["--json"]))
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check():
    code, data = invoke()
    assert code == 0 and data["meta"]["total"] == len(data["results"]) == 3
    assert "stale" in data["meta"]["note"] and data["meta"]["latest_data"].endswith("+13:00")
    rere, culvert, mata = data["results"]
    assert rere["estimated_completion_quarter"] is None and not rere["estimate_issue"]
    assert culvert["estimated_completion_quarter"] is None and "1900" in culvert["estimate_issue"]
    assert mata["category"] == "Destroyed Bridges" and mata["phase"] == "5 - Construction"
    assert mata["estimated_completion_quarter"] == "Apr-Jun 2027"
    assert invoke("--road", "Whare’kopae", "--site", "re’re")[1]["results"] == [rere]
    assert invoke("--road", "Wharekopae", "--site", "rere")[1]["results"] == [rere]
    code, geo = invoke("--bbox", "177.6,-38.55,177.62,-38.53", "--format", "geojson")
    feature, = geo["features"]
    assert code == 0 and geo["type"] == "FeatureCollection" and geo["meta"]["returned"] == 1
    assert feature["geometry"]["coordinates"] == [rere["longitude"], rere["latitude"]]
    assert invoke("--road", "Whāre’kopae Rd.")[1]["results"] == [rere]
    assert invoke("--site", "Māta–Huiarua", "--road", "Mata Rd Upper")[1]["results"] == [mata]
    # Preserve literal substring searches for parenthesised and numbered sites.
    assert invoke("--site", "(")[1]["results"] == [mata]
    assert invoke("--road", ")")[1]["results"] == [mata]
    numbered = deepcopy(MAP)
    numbered["features"][0]["attributes"]["site_name"] = "MANGAHEIA NO. 1 BRIDGE"
    assert [r["id"] for r in invoke("--site", ".", page=numbered)[1]["results"]] == [514]
    assert invoke("--category", "Destroyed–Bridges", "--event", "Gābrielle",
                  "--phase", "5 Construction")[1]["results"] == [mata]
    assert invoke("--phase", "Construction", "--road", "Taumata")[1]["results"] == [culvert]
    for args in (("--site", "unknown"), ("--bbox", "0,0,1,1"), ("--event", "Other")):
        code, result = invoke(*args)
        assert code == 0 and not result["results"] and "None listed" in result["meta"]["note"]
    for args in (("--road", "  "), ("--site", "‘–’"), ("--category", "()"),
                 ("--format", "geojson", "--bbox", "nan,0,180,90")):
        assert invoke(*args)[0] == 2
    for page in (dict(MAP, features=[]), dict(MAP, exceededTransferLimit=True),
                 dict(MAP, spatialReference={"wkid": 2193}), {"error": {}},
                 dict(MAP, features=MAP["features"][:2])):
        assert invoke(page=page)[0] == 6
    for key, value in (("objectid", 514), ("event", []), ("phase", ""), ("estimated_completion_date", "2027"),
                       ("last_edited_date", 4000000000000)):
        damaged = deepcopy(MAP)
        damaged["features"][2]["attributes"][key] = value
        if key == "objectid":
            assert invoke(page=damaged)[0] == 6
            continue
        code, partial = invoke("--road", "Wharekopae", page=damaged)
        assert code == 0 and partial["results"] == [rere]
        meta = partial["meta"]
        assert meta["total"] == 3 and meta["skipped_count"] == 1
        assert meta["skipped_ids"] == [565] and "565" in meta["note"]
        assert invoke("--site", "Mata", page=damaged)[0] == 6
    damaged = deepcopy(MAP)
    del damaged["features"][0]["attributes"]["site_name"]
    code, partial = invoke("--format", "geojson", page=damaged)
    assert code == 0 and len(partial["features"]) == 2 and partial["meta"]["skipped_ids"] == [514]
    damaged["features"][0] = None
    assert invoke(page=damaged)[1]["results"] == [culvert, mata]
    assert invoke(page=dict(MAP, features=[None] * 3))[0] == 6
    assert invoke(index=cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(page=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(page=cli.nzfetch.FetchError("timeout"))[0] == 5


def check_empty():
    index, empty = json.loads((SKILL / "tests/fixtures/empty.json").read_text())
    legacy = dict(MAP, features=[])
    assert invoke(index=index, page=legacy)[0] == 0
    assert invoke(index=index, page=dict(legacy, status="offline"))[0] == 6
    for count in (1, False, 0.0):
        assert invoke(index=index, page=dict(legacy, count=count))[0] == 6
    assert invoke(index=dict(INDEX, count=0))[0] == 6
    for count, code in ((0, 0), (False, 6), (1, 6)):
        with patch.object(cli, "fetch_json", side_effect=[dict(index, objectIds=None), {"count": count}, legacy]) as get:
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(["--json"]) == code
            assert get.call_args_list[1].args[0] == cli.QUERY + "returnCountOnly=true"
            if not code:
                assert not json.loads(out.getvalue())["results"] and get.call_count == 3
    assert invoke(index=index, page=empty)[0] == 0
    assert invoke(index=dict(index, objectIds=None), page=empty)[0] == 6
    for bad in ({"features": []}, dict(empty, count=1), dict(empty, next="page2"),
                dict(empty, exceededTransferLimit=True)):
        assert invoke(index=index, page=bad)[0] == 6
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli, "fetch_json", side_effect=[index, empty]), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    path = cli.SOURCE_URL + "/query"
    query = "where=1%3D1&f=json&returnIdsOnly=true"
    url = path + "?" + query
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    dropped = path + "?" + query.partition("&")[2]
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())[0]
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
        assert invoke(index=error)[0] == expected
    check_redirects()
    check_empty()
    check()
    smoke_test.fixture()
    raise SystemExit(run_contract_test(SKILL))
