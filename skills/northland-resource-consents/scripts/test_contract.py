#!/usr/bin/env python3
"""Exercise all layer types, multi-page results and inconsistent responses."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
BOX = ["--bbox", "174.319,-35.73,174.326,-35.724"]
EMPTY = json.loads((SKILL / "tests/fixtures/empty.json").read_text())
A = [174.32, -35.727]
B = [174.321, -35.726]
C = [174.322, -35.727]


def page(kind, coords, key=9):
    data = deepcopy(SAMPLE["page"])
    f = data["features"][0]
    f["geometry"] = dict(type=kind, coordinates=coords)
    f["id"] = f["properties"]["OBJECTID"] = key
    return data


def query(replies, args=BOX):
    with patch.object(cli, "fetch_json", side_effect=replies):
        return cli.lookup([*args, "--json"])


def fixtures():
    index = SAMPLE["index"]
    replies = [SAMPLE["layers"], index, SAMPLE["page"], index, page("MultiLineString", [[A, B]]),
               index, page("Polygon", [[A, B, C, A]])]
    for bbox in ("174.2,-35.73,174.3,-35.729", "174.25,-35.4,174.26,-35.3"):
        assert query(replies, ["--bbox", bbox])["meta"]["total"] == 3
    for bbox in ("174.2,-35.73,174.30000001,-35.729", "174.25,-35.4,174.26,-35.29999999"):
        assert query([], ["--bbox", bbox])["error"]["code"] == 2
    data = query(replies)
    assert data["meta"]["total"] == 3 and data["meta"]["distinct_known_references"] == 1
    assert data["results"][0]["subtype"] is None and data["results"][0]["recorded_status"] == "Expired"
    assert data["meta"]["retrieved_at"].endswith("Z") and "stale" in data["meta"]["warning"]
    geo = query(replies, [*BOX, "--format", "geojson"])
    assert [r["properties"] for r in geo["features"]] == data["results"]
    assert len({r["id"] for r in geo["features"]}) == 3
    with patch.object(cli, "BATCH", 1):
        more = query([SAMPLE["layers"], dict(index, objectIds=[10, 9]), SAMPLE["page"],
                      page("Point", B, 10), EMPTY, EMPTY])
        assert more["meta"]["total"] == 2 and more["meta"]["paging_complete"]


def reference_and_partial():
    layers, index = SAMPLE["layers"], SAMPLE["index"]
    replies = [layers, index, SAMPLE["page"], EMPTY, EMPTY]
    for args in [[], BOX]:
        with patch.object(cli, "get", side_effect=replies) as get:
            result = cli.lookup([*args, "--reference", "‘Tēst.123’"])
        row, = result["results"]
        assert [row["longitude"], row["latitude"]] == A
        for call in get.call_args_list[1:]:
            assert call.kwargs["where"] == "UPPER(IRISID) = 'TEST.123'"
            assert ("geometry" in call.kwargs) == bool(args)
    with patch.object(cli, "lookup", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main(BOX) == 0
    assert "174.32, -35.727" in out.getvalue()
    dashed = query([layers, EMPTY, EMPTY, EMPTY], ["--reference", "‘aut–000001–02–03’"])
    assert dashed["meta"]["reference"] == "AUT.000001.02.03"
    marked = deepcopy(SAMPLE["page"])
    marked["features"][0]["properties"]["IRISID"] = "IN ERROR AUT.000001.02.03"
    match = query([layers, index, marked, EMPTY, EMPTY], ["--reference", "in error AUT.000001.02.03"])
    assert match["results"][0]["reference"] == "IN ERROR AUT.000001.02.03"
    assert query([layers, index, marked, EMPTY, EMPTY], ["--reference", "AUT.000001.02.03"])["error"]["code"] == 6
    assert query(replies, ["--reference", "TEST.999"])["error"]["code"] == 6
    assert query([], ["--reference", "%"])["error"]["code"] == 2
    for bad in [None, page("Point", [999, 99], 10)["features"][0],
                dict(page("Point", A, 10)["features"][0], properties={})]:
        mixed = dict(SAMPLE["page"], features=[bad, SAMPLE["page"]["features"][0]])
        data = query([layers, dict(index, objectIds=[9, 10]), mixed, index, page("Point", A), EMPTY])
        assert data["meta"]["skipped_ids"] == ["Point 10", "Line 9"]
        assert data["meta"]["skipped_count"] == 2 and data["meta"]["total"] == 1
        assert data["meta"]["layers"][1]["skipped_count"] == 1
        assert "None listed for Polygon" in data["meta"]["warning"]
        assert "Skipped 2" in data["meta"]["warning"]
        assert data["results"] == [row]


def hostile():
    layers, index = SAMPLE["layers"], SAMPLE["index"]
    for args in ([], ["--bbox", "0,0,1,1"], ["--bbox", "NaN,0,1,1"], [*BOX, "--format", "csv"]):
        assert query([], args)["error"]["code"] == 2
    for bad in ({}, dict(EMPTY, features=[{}]), dict(EMPTY, count=1), dict(EMPTY, objectIds=None)):
        assert query([layers, bad, EMPTY, EMPTY])["error"]["code"] == 6
    assert query([layers, dict(index, objectIds=list(range(1, 202)))])["error"]["code"] == 2
    for bad in (dict(SAMPLE["page"], features=[]), page("Point", A, 10), page("Point", [200, 30]),
                page("LineString", [A, B]), dict(SAMPLE["page"], properties={"exceededTransferLimit": True}),
                {"error": {}}, {}, None):
        result = query([layers, index, bad, EMPTY, EMPTY])
        assert result["error"]["code"] == 6 and not result["results"]
    assert query([layers, EMPTY, EMPTY, index, page("Polygon", [[A, B, C]])])["error"]["code"] == 6
    assert query([layers, dict(index, objectIds=[9, 9])])["error"]["code"] == 6
    for field in ("CurrentStatus", "IRISID"):
        bad = deepcopy(layers)
        bad["layers"][2]["fields"] = [f for f in layers["layers"][2]["fields"] if f["name"] != field]
        assert query([bad])["error"]["code"] == 6
    bad = deepcopy(layers)
    bad["layers"][1]["editingInfo"]["dataLastEditDate"] = 4102444800000
    assert query([bad])["error"]["code"] == 6
    assert query([cli.nzfetch.Blocked("block")])["error"]["code"] == 4
    assert query([cli.nzfetch.UnexpectedReply("404")])["error"]["code"] == 6
    assert query([layers, EMPTY, {"error": {"code": 503}}])["error"]["code"] == 5
    assert query([{"error": {"code": 429}}])["error"]["code"] == 4
    assert query([layers, index, SAMPLE["page"], cli.nzfetch.FetchError("timeout")])["error"]["code"] == 5
    error = query([cli.nzfetch.RateLimited("429", retry_after="45")])["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"


def check_redirects():
    empty = json.loads((SKILL / "tests/fixtures/empty.json").read_text())
    for change in ("same", "canonical", "drop", "duplicate", "host", "other"):
        replies = iter([SAMPLE["layers"], empty, empty, empty])

        def send(url, **options):
            path, query = url.split("?", 1)
            if path.endswith("/query"):
                fields = query.split("&")
                if change == "drop":
                    fields = [p for p in fields if not p.startswith("geometry=")]
                elif change == "duplicate":
                    fields.append("geometry=")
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
            assert cli.main([*BOX, "--json"]) == (0 if change in ("same", "canonical") else 6), out.getvalue()


def check_empty():
    replies = [SAMPLE["layers"], EMPTY, EMPTY, EMPTY]
    for flags in ([], ["--json"], ["--format", "json"], ["--format=json"]):
        with patch.object(cli, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*BOX, *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_redirects()
    check_empty()
    fixtures()
    reference_and_partial()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
