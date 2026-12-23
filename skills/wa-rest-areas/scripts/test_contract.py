#!/usr/bin/env python3
"""Offline checks with a trimmed WA Road Stopping Places extract."""
import copy
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def check_places():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    catalogue = {"success": True, "result": {
        "name": "mrwa-road-stopping-places", "state": "active", "license_id": "cc-by",
        "resources": [{"url": cli.LAYER}], "last_updated_on": "2001-02-01"
    }}

    def run(*args, data=sample, count=2, error=None):
        replies = [data, {"count": count}, catalogue]
        with patch.object(cli.nzfetch, "fetch_json", side_effect=error or replies):
            return cli.run(["find", *args])

    result = run("PILBARA", "--facility", "stay-24h")
    assert result["meta"]["matches"] == 2 and result["meta"]["latest_data"] == "2001-02-01"
    assert "over 30 days" in result["meta"]["note"]
    assert run("Broome")["results"][0]["REST_AREA_NAME"] == "Private Sandfire"
    features = run("--bbox", "116,-21,117,-20", "--format", "geojson")["features"]
    assert len(features) == 1 and features[0]["id"] == 38
    assert features[0]["geometry"]["coordinates"] == [116.77730675949991, -20.795474373432597]
    for args in (("absent",), ("--facility", "bogus"), ("--page", "0"), ("--page", "2"),
                 ("--bbox", "inf,-21,117,-20")):
        assert run(*args)["error"]["code"] == 2
    many = copy.deepcopy(sample)
    for n in range(24):
        row = copy.deepcopy(sample["features"][0])
        row["attributes"]["OBJECTID"] = n + 1
        many["features"].append(row)
    second = run("--page", "2", data=many, count=26)
    assert second["meta"]["paging_finished"] and [r["OBJECTID"] for r in second["results"]] == [75]
    assert run(data=many, count=26)["meta"]["next_page"] == 2
    changed = copy.deepcopy(sample)
    attrs = changed["features"][0]["attributes"]
    attrs.update(NUMBER_OF_TOILETS=None, STAY_24_HOUR="Unknown")
    for facility in ("toilets", "stay-24h"):
        info = run("--facility", facility, data=changed)["meta"]
        assert info["unknown_facility_excluded"] == info["returned"] == 1
    attrs["NUMBER_OF_TOILETS"] = 0
    assert run("--facility", "toilets", data=changed)["meta"]["unknown_facility_excluded"] == 0
    del attrs["NATURAL_SHADE"]
    for data in (changed, {"error": {}}, dict(sample, exceededTransferLimit=True), dict(sample, features=[])):
        assert run(data=data)["error"]["code"] == 6
    assert run(count=3)["error"]["code"] == 6
    assert run(error=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert run(error=cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    limited = run(error=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert limited["error"]["retry_after"] == "20" and limited["results"] == []


if __name__ == "__main__":
    from contract_test import audit_skill
    audit = audit_skill(ROOT)
    check_places()
    audit["checks"].append("stopping_places")
    print(json.dumps(audit))
    sys.exit(0 if audit["ok"] else 1)
