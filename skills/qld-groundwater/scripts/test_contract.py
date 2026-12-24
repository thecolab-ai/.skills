#!/usr/bin/env python3
"""Offline CLI checks for the Queensland monitoring layer and level reports."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, TODAY, check_fixture
from contract_test import audit_skill


def invoke(replies, code, *args):
    out = io.StringIO()
    with patch.object(cli, "local_date", return_value=TODAY), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=replies), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=replies):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_map():
    page = json.loads((SAMPLES / "map.json").read_text())
    args = ("bores", "--bbox", "151.6,-27.8,151.9,-27.3")
    result = invoke([{"count": 1}, page], 0, *args)
    assert result["results"][0]["rn"] == "123" and result["meta"]["paging_complete"]
    first = page["features"][0]
    second = dict(first, attributes=dict(first["attributes"], rn_char="456", objectid=2,
                                         water_level_data_url=cli.REPORT + "456"))
    broken = dict(first, attributes=dict(first["attributes"], facility_type_decode=None))
    replies = [{"count": 2}, dict(page, features=[broken, second])]
    partial = invoke(replies, 0, *args)
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"][0]["rn"] == "123"
    assert partial["results"] == [dict(result["results"][0], rn="456", report_url=cli.REPORT + "456")]
    geo = invoke(replies, 0, *args, "--format", "geojson")
    assert len(geo["features"]) == 1 and geo["features"][0]["properties"]["rn"] == "456"
    assert geo["meta"]["skipped"][0]["position"] == 1
    for conflict in (first, dict(first, attributes=dict(first["attributes"], objectid=3)),
                     dict(first, attributes=dict(first["attributes"], rn_char="789",
                                                 water_level_data_url=cli.REPORT + "789"))):
        duplicate = invoke([{"count": 3}, dict(page, features=[first, conflict, second])], 0, *args)
        assert duplicate["meta"]["partial"] and duplicate["meta"]["skipped_count"] == 2
        assert [r["position"] for r in duplicate["meta"]["skipped"]] == [1, 2]
        assert duplicate["results"] == partial["results"]
    with patch.object(cli, "SIZE", 1):
        more = invoke([{"count": 2}, dict(page, exceededTransferLimit=True)], 0, *args)
        assert more["meta"]["next_page"] == 2 and not more["meta"]["paging_complete"]
        end = invoke([{"count": 2}, page], 0, *args, "--page", "2", "--format", "geojson")
        assert "resultOffset=1" in end["meta"]["source_url"] and end["meta"]["partial"]
        assert end["type"] == "FeatureCollection" and end["features"][0]["geometry"]["coordinates"] == [151.7, -27.6]
    for box in ("nan,-27,152,-26", "151,-27,152,-28"):
        invoke([], 2, "bores", "--bbox", box)
    invoke([{"count": 0}], 2, *args)
    invoke([{"count": 1}], 2, *args, "--page", "2")
    invoke([{"error": {}}], 6, *args)
    invoke([{"count": 2}, page], 6, *args)
    invoke([{"count": 1}, dict(page, exceededTransferLimit=True)], 6, *args)
    page["features"][0]["geometry"]["x"] = 150
    invoke([{"count": 1}, page], 6, *args)


def check_report():
    text = (SAMPLES / "levels.csv").read_text()
    args = ("levels", "123")
    data = invoke([text], 0, *args)
    assert data["meta"]["latest_data"] == "2026-11-05" and data["meta"]["records_scanned"] == 4
    assert data["results"][-1]["quality_code"] == "2" and "Note, example" not in str(data)
    for prefix in (" 123,A,", "123,A ,", "123 , A,"):
        padded = text.replace("123,A,05", prefix + "05")
        result = invoke([padded], 0, *args)
        assert result["results"] == data["results"] and not result["meta"]["partial"], prefix
    unavailable = text.replace(",104,", ",N/A,").replace(",106.98,", ",N/A,")
    rows = invoke([unavailable], 0, *args)["results"]
    assert rows[:-1] == data["results"][:-1]
    assert rows[-1] == dict(data["results"][-1], elevation_meas_m=None)
    assert invoke([text.replace("-5.0", "N/A")], 0, *args)["results"][0]["measurement_m"] is None
    invoke([], 2, "levels", "unknown")
    invoke([text], 6, "levels", "456")
    for old, new, kept in (("-5.0", "unknown", [1, 2]), ("-6.0", "nan", [0, 1, 2]),
                           ("05/11/2026", "05/11/2027", [2]), ("05/11/2026", "unknown", [2])):
        partial = invoke([text.replace(old, new)], 0, *args)
        assert partial["meta"]["partial"] and partial["meta"]["records_scanned"] == 4
        assert partial["meta"]["skipped_count"] == text.count(old)
        assert partial["meta"]["skipped"][0]["pipe"] == "A"
        assert partial["results"] == [data["results"][j] for j in kept]
    damaged = text.replace("-5.0", "unknown").replace(",,,R,105.5", ",,unknown,R,105.5")
    assert invoke([damaged], 0, *args)["results"] == data["results"][-1:]
    for bad in ("", text[:text.index("\n")+1], text[:-1], text.replace("Pipe", "Other"),
                text.replace("2026", "2027").replace("2022", "2027")):
        invoke([bad], 6, *args)
    invoke(["<html><title>Request Rejected</title>"], 4, *args)
    invoke([cli.nzfetch.Blocked("blocked")], 4, *args)
    invoke([cli.nzfetch.FetchError("timeout")], 5, *args)
    limited = invoke([cli.nzfetch.RateLimited("HTTP 429", retry_after="30")], 4, *args)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_map()
    check_report()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
