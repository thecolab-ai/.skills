#!/usr/bin/env python3
"""Check directory completeness, local selection and one live listing."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    info, index, features = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def lookup(*args, header=info, ids=index, records=features):
        with patch.object(cli, "fetch_json", side_effect=[header, ids, records]):
            return cli.run(list(args) or ["--state", "NSW"])

    result = lookup("--state", "nsw", "--limit", "1")
    assert result["meta"]["partial"] and result["meta"]["matched"] == 2
    assert result["meta"]["latest_data"].startswith("2026-08-28")
    edited = json.loads(json.dumps(features).replace("Penrith", "Galiwin’ku"))
    assert lookup("Galiwin'ku", records=edited)["results"][0]["name"].startswith("Galiwin’ku")
    assert lookup("Penrith")["results"][0]["website"] is None
    broken = json.loads(json.dumps(features))
    penrith = broken["features"][1]["attributes"]
    penrith["EXTERNAL_LINK_ClinicWebsite"] = " "
    assert lookup("Penrith", records=broken)["results"][0]["website"] is None
    for bad_link in ("https://[", "javascript:test", "https://user@example.com", 12):
        penrith["EXTERNAL_LINK_ClinicWebsite"] = bad_link
        data = lookup("Penrith", records=broken)
        assert data["results"][0]["website"] is None and "Penrith" in data["meta"]["warning"]
    penrith["Address"] = ""
    meta = lookup("0820", records=broken)["meta"]
    assert meta["partial"] and "26" in meta["warning"] and meta["matched"] == 1
    penrith["OBJECTID"] = 42
    assert lookup("0820", records=broken)["error"]["code"] == 6
    assert lookup("0820")["results"][0]["state"] == "NT"
    point = lookup("--bbox", "146.9,-36.1,146.95,-36.06", "--format", "geojson")
    assert point["features"][0]["geometry"]["coordinates"][0] > 146
    assert lookup("Unknown")["error"]["code"] == 2
    assert lookup(header=dict(info, editingInfo={"dataLastEditDate": 1}))["error"]["code"] == 6
    assert lookup(ids=dict(index, objectIds=[1, 2, 999]))["error"]["code"] == 6
    for bad in (dict(features, features=[]), dict(features, exceededTransferLimit=True),
                dict(features, spatialReference={"wkid": 3857}), {"error": {}},
                dict(features, features=[features["features"][0]] * 3)):
        assert lookup(records=bad)["error"]["code"] == 6
    assert lookup(header=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    limited = lookup(header=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    assert lookup(header=cli.nzfetch.FetchError("down"))["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    live = cli.run(["Penrith", "--state", "NSW"])
    assert live["results"] and live["meta"]["paging_complete"], live
    print("PASS", live["meta"]["total_clinics"], live["results"][0]["name"])
