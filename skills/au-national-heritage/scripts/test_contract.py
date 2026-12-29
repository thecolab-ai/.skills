#!/usr/bin/env python3
"""Verify place grouping, limits and failure cases offline."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, INDEX, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, layer=SAMPLE, index=INDEX, failure=None):
    with patch.object(cli, "get", side_effect=failure or [index, layer]):
        result = cli.lookup(list(args))
    assert result.get("error", {}).get("code", 0) == expected, result
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    assert bool(result["results"]) == (expected == 0)
    return result


def check_legacy_fields():
    legacy = deepcopy(SAMPLE)
    next(f for f in legacy["fields"] if f["name"] == "URL")["type"] = None
    invoke(layer=legacy, expected=6)
    legacy["fields"] = [f for f in legacy["fields"] if f["name"] != "URL"]
    for feature in legacy["features"]:
        del feature["attributes"]["URL"]
    row, = invoke("--id", "105738", layer=legacy)["results"]
    assert row["name"] == "Sydney Opera House" and row["source_links"] == []
    legacy["fields"] = [f for f in legacy["fields"] if f["name"] != "STATUS"]
    invoke(layer=legacy, expected=6)


def check_place_text():
    layer = deepcopy(SAMPLE)
    attrs = layer["features"][3]["attributes"]
    attrs["NAME"] = "Sydney\u00a0Opera House"
    row, = invoke("--name", "Sȳdney Opera", layer=layer)["results"]
    assert row["name"] == attrs["NAME"]
    attrs["NAME"] = "Broken\ud800"
    note = invoke(layer=layer)["meta"]["note"]
    assert "OBJECTID 29" in note and "\ud800" not in note


def check_empty():
    import io
    from contextlib import redirect_stdout

    folder = Path(__file__).resolve().parents[1] / "tests/fixtures"
    index = json.loads((folder / "empty-ids.json").read_text())
    layer = json.loads((folder / "empty-features.json").read_text())
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "get", side_effect=[index, layer]):
            assert cli.main([] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No places listed" in out.getvalue()
    def conflicting(url, **opts):
        body = b'{"objectIdFieldName":"OBJECTID","objectIds":[9],"objectIds":null}'
        return (body if "returnIdsOnly" in url else json.dumps(layer).encode()), "", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=conflicting):
        assert cli.lookup([])["error"]["code"] == 6
    invoke(index=index, expected=6)
    invoke(index=index, layer=dict(layer, exceededTransferLimit=True), expected=6)
    invoke(index=index, layer={"objectIdFieldName": "OBJECTID", "features": []}, expected=6)
    invoke(index=dict(INDEX, objectIds=[]), layer=dict(SAMPLE, features=[]), expected=6)


def check_redirects():
    def reply(url, **opts):
        body = INDEX if "returnIdsOnly" in url else SAMPLE
        return json.dumps(body).encode(), "", url.replace("%3D", "=").replace(",", "%2C")

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        assert cli.lookup([])["meta"]["total_places"] == 4
    for target in ("returnIdsOnly", "outFields"):
        def changed(url, **opts):
            body, content, final = reply(url)
            return body, content, final.replace("where=1=1&", "") if target in url else final

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=changed):
            assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_legacy_fields()
    check_place_text()
    check_redirects()
    check_empty()
    assert invoke("--name", "Móun’tains")["results"][0]["place_id"] == 105696
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    meta = invoke("--listed")["meta"]
    assert meta["returned"] == 3 and meta["total_places"] == 4 and meta["total_features"] == 7
    row, = invoke("--state", "act", "--kind", "natural")["results"]
    assert len(row["states"]) == 3 and row["register_date"] == "2008-11-07"
    assert invoke("--name", "mountains")["results"][0]["place_id"] == 105696
    for args in (["--state", "NA"], ["--kind", "N"], ["--name", " "], ["--id", "99"],
                 ["--name", "missing"], ["--name", "mountains", "--listed"]):
        invoke(*args, expected=2)
    invoke(index=dict(INDEX, objectIds=INDEX["objectIds"][:-1]), expected=6)
    invoke(layer=dict(SAMPLE, exceededTransferLimit=True), expected=6)
    invoke(layer=dict(SAMPLE, features=[]), expected=6)
    invoke(layer=dict(error="unavailable"), expected=6)
    for status, expected in ((429, 4), (503, 5), (400, 6)):
        body = json.dumps({"error": {"code": status}}).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "", url)) as fetch:
            assert cli.lookup([])["error"]["code"] == expected
            fetch.assert_called_once()
    row, = invoke("--state", "Tāsmānia", "--kind", "Nātural")["results"]
    assert row["source_links"] == [SAMPLE["features"][4]["attributes"]["URL"]]
    layer = deepcopy(SAMPLE)
    layer["features"][3]["attributes"]["URL"] = "https://example.invalid/"
    assert invoke("--id", "105738", layer=layer)["results"][0]["source_links"] == []
    for change in (dict(REGISTER_DATE=1), dict(UPDATED=4102444800000), dict(CLASS=None)):
        layer = deepcopy(SAMPLE)
        layer["features"][0]["attributes"].update(change)
        partial = invoke("--id", "105891", layer=layer)
        assert partial["results"][0]["states"] == ["ACT", "VIC"]
        assert partial["meta"]["skipped_count"] == 1
        assert "OBJECTID 91" in partial["meta"]["skipped_records"][0]
        assert "Australian Alps" in partial["meta"]["note"]
        invoke("--state", "NSW", "--id", "105891", layer=layer, expected=6)
    layer = deepcopy(SAMPLE)
    broken = deepcopy(SAMPLE)
    broken["features"][0] = None
    assert invoke(layer=broken)["meta"]["skipped_records"] == ["OBJECTID 91 (missing attributes or ID)"]
    layer["features"][0]["attributes"]["STATUS"] = "Conflicting status"
    partial = invoke(layer=layer)
    assert partial["meta"]["skipped_count"] == 3 and partial["meta"]["returned"] == 3
    invoke("--id", "105891", layer=layer, expected=6)
    layer["features"][0]["attributes"]["OBJECTID"] = 999
    invoke(layer=layer, expected=6)
    for feature in layer["features"]:
        feature["attributes"]["CLASS"] = None
    layer["features"][0]["attributes"]["OBJECTID"] = 91
    invoke(layer=layer, expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    rate = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
