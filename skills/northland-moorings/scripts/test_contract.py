#!/usr/bin/env python3
"""Exercise missing labels, mismatched pages, geometry and service failures."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE

OLD = {"serviceItemId": cli.ITEM, "editingInfo": {"dataLastEditDate": 1600000000000},
       "objectIdField": "OBJECTID", "name": "Moorings", "geometryType": "esriGeometryPoint",
       "fields": [{"name": key} for key in cli.FIELDS.split(",")]}
IDS = {"objectIdFieldName": "OBJECTID", "objectIds": [8, 3]}
BOX = ("--bbox", "174,-35.3,174.2,-35.1")


def check(expected, *args, pages=(OLD, IDS, SAMPLE)):
    with patch.object(cli, "fetch_json", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.LAYER and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == len(pages)
        for i, call in enumerate(fetch.call_args_list[1:]):
            params = parse_qs(urlsplit(call.args[0]).query)
            if args[0] == "a10":
                assert "UPPER(MooringNumber) LIKE '%A10%'" in params["where"][0]
            if "--bbox" in args:
                assert params["inSR"] == ["4326"] and "geometry" in params
            if i:
                assert params["resultOffset"] == [str(i - 1)]
                assert params["outFields"] == [cli.FIELDS]
        return data


def checks():
    for args in [(), (" ",), ("%",), ("A'B%",), ("--bbox", "173,nan,174,-34")]:
        check(2, *args, pages=())
    check(2, "A1")
    check(0, "UNKNOWN", pages=(OLD, dict(IDS, objectIds=[])))
    check(2, *BOX, pages=(OLD, dict(IDS, objectIds=list(range(501)))))
    check(6, "a10", pages=(OLD, dict(IDS, count=0)))
    data = check(0, "a10")
    assert data["meta"]["total"] == 1 and data["meta"]["candidates"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"].startswith("2020") and "stale" in str(data["meta"]["warnings"])
    assert data["results"][0]["number"] == "A10" and data["meta"]["length_unit"] is None
    for variant in ["‘ā–10’", "A 10", "a—10"]:
        assert check(0, variant)["results"] == data["results"]
    # Check the server predicate too. A permissive fixture alone hides false negatives.
    printed = deepcopy(SAMPLE)
    printed["features"][0]["attributes"]["MooringNumber"] = "A-10"
    with patch.object(cli, "get", side_effect=[OLD, IDS, printed]) as get:
        assert cli.lookup(["A-10"])["results"][0]["number"] == "A-10"
    for call in get.call_args_list[1:]:
        assert "LIKE '%A[ -]10%'" in call.kwargs["where"]
    # Keep suffix punctuation significant. Only the prefix can be separated.
    printed["features"][0]["attributes"]["MooringNumber"] = "A10-2"
    printed["features"][1]["attributes"]["MooringNumber"] = "A10 2"
    assert check(0, "A10-2", pages=(OLD, IDS, printed))["meta"]["total"] == 1
    legacy = deepcopy(SAMPLE)
    for feature in legacy["features"]:
        del feature["attributes"]["IRISID"]
    old = check(0, "a10", pages=(OLD, IDS, legacy))
    assert old["results"][0]["reference"] is None and "IRISID" in str(old["meta"]["warnings"])
    assert data["results"][0]["reference"] == "TEST.123"
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["a10"]) == 0
    assert "IRIS TEST.123" in out.getvalue()
    data = check(0, *BOX)
    assert data["results"][1]["reference"] is None
    assert data["results"][1]["max_vessel_length_permitted"] is None
    first = dict(SAMPLE, features=SAMPLE["features"][:1], exceededTransferLimit=True)
    last = dict(SAMPLE, features=SAMPLE["features"][1:])
    data = check(0, "--format", "geojson", "--bbox", "174,-35.3,174.1,-35.1", pages=(OLD, IDS, first, last))
    assert data["meta"]["candidates"] == 2 and data["meta"]["total"] == 1
    assert data["features"][0]["geometry"]["coordinates"] == [174.1, -35.2]
    for changes in ({"geometry": {"x": None}}, {"geometry": {"y": -3}},
                    {"attributes": {"MaxVesselLengthPermitted": "7m"}}, {"attributes": {"OBJECTID": None}}):
        bad = deepcopy(SAMPLE)
        for key, fields in changes.items():
            bad["features"][0][key].update(fields)
        result = check(0, *BOX, pages=(OLD, IDS, bad))
        assert result["meta"]["skipped_count"] == 1 and result["meta"]["skipped_ids"] == [3]
        assert result["meta"]["candidates"] == 2 and result["meta"]["total"] == 1
        assert result["results"][0]["id"] == 8 and "Skipped 1" in str(result["meta"]["warnings"])
        check(6, "a10", pages=(OLD, IDS, bad))
    bad = deepcopy(SAMPLE)
    del bad["features"][1]["attributes"]["ActivitySubType"]
    result = check(0, *BOX, "--format", "geojson", pages=(OLD, IDS, bad))
    assert result["meta"]["skipped_ids"] == [8] and result["features"][0]["properties"]["id"] == 3
    bad["features"][0]["geometry"] = None
    check(6, *BOX, pages=(OLD, IDS, bad))
    for page in [{}, last, dict(SAMPLE, features=[]), dict(SAMPLE, spatialReference={"wkid": 2193})]:
        check(6, *BOX, pages=(OLD, IDS, page))
    check(6, *BOX, pages=(OLD, IDS, first, dict(first, exceededTransferLimit=False)))
    check(6, *BOX, pages=(OLD, dict(IDS, exceededTransferLimit=True)))
    check(6, *BOX, pages=(dict(OLD, editingInfo={"dataLastEditDate": 9999999999999}),))
    check(4, *BOX, pages=(cli.nzfetch.Blocked("403"),))
    check(4, *BOX, pages=(OLD, {"error": {"code": 429}}))
    check(5, *BOX, pages=(cli.nzfetch.FetchError("timeout"),))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(4, *BOX, pages=(limited,))["error"]["retry_after"] == "120"


def check_redirects():
    empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for change in ("same", "canonical", "drop", "duplicate", "host", "other"):
        replies = iter([OLD, empty])

        def send(url, **options):
            path, query = url.split("?", 1)
            if path.endswith("/query"):
                fields = query.split("&")
                if change == "drop":
                    fields = [p for p in fields if not p.startswith("where=")]
                elif change == "duplicate":
                    fields.append("where=")
                elif change == "host":
                    path = path.replace("services2.arcgis.com", "example.invalid")
                elif change == "other":
                    path += "/other"
                query = "&".join(reversed(fields)).replace("+", "%20")
            final = url if change == "same" or not path.endswith(("/query", "/other")) else path + "?" + query
            if change == "canonical" and path.endswith("/query"):
                final = path + "/?" + query
            return json.dumps(next(replies)).encode(), "application/json", final

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=send), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["ZZZZNO1234567", "--json"]) == (0 if change in ("same", "canonical") else 6), out.getvalue()


def check_empty():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    empty = json.loads((fixtures / "empty.json").read_text())
    zero = json.loads((fixtures / "count-zero.json").read_text())
    check(0, "UNKNOWN", pages=(OLD, empty))
    for bad in ({}, dict(empty, features=[{}]), dict(empty, count=False), dict(empty, count=1), dict(empty, objectIds="")):
        check(6, "UNKNOWN", pages=(OLD, bad))
    for count in (1, None):
        with patch.object(cli, "fetch_json", side_effect=[OLD, dict(empty, objectIds=None), {"count": count}]), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["UNKNOWN", "--json"]) == 6
    for flags in (["--json"], []):
        args = ["UNKNOWN"] + flags
        with patch.object(cli, "fetch_json", side_effect=[OLD, dict(empty, objectIds=None), zero]), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["filters", "geometry", "coverage", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
