#!/usr/bin/env python3
"""Offline checks with a trimmed WA Public Boat Ramps extract."""
import copy
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def check_ramps():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    catalogue = {"success": True, "result": {
        "name": "boat-ramps", "state": "active", "license_id": "cc-by",
        "resources": [{"url": cli.LAYER}], "last_updated_on": "2001-02-01"
    }}

    def run(*args, data=sample, extra=0, error=None):
        replies = [catalogue]
        for layer in data:
            replies.extend([layer, {"count": len(layer["features"]) + extra}])
        with patch.object(cli.nzfetch, "fetch_json", side_effect=error or replies):
            return cli.run(["find", *args])

    for flags in (["--json"], ["--format", "json"], ["--format=json"]):
        for text, expected in (("Jurien Bay", 0), ("absent", 2)):
            out = io.StringIO()
            replies = [catalogue, sample[0], {"count": 2}, sample[1], {"count": 2}, sample[2], {"count": 2}]
            with patch.object(cli.nzfetch, "fetch_json", side_effect=replies), redirect_stdout(out):
                assert cli.main(["find", text, *flags]) == expected
            data = json.loads(out.getvalue())
            if expected:
                assert data["error"]["code"] == expected and not data["results"]
            else:
                assert data["results"][0]["objectid"] == 165

    result = run("jurien BAY", "--kind", "sealed")
    assert result["meta"]["matches"] == 1 and result["meta"]["directory_total"] == 6
    assert result["meta"]["latest_data"] == "2001-02-01" and "over 90 days" in result["meta"]["note"]
    assert result["results"][0]["trailer_car_parks"] == 100
    assert run("Halls Head")["results"][0]["finger_jetties"] is None
    assert run("Turkey Point")["results"][0]["finger_jetties"] == 0
    features = run("--kind", "paddle", "--bbox", "115,-33,116,-31", "--format", "geojson")["features"]
    assert len(features) == 1 and features[0]["id"] == 163
    assert features[0]["geometry"]["coordinates"] == [115.75150680195561, -32.00728501256993]
    assert features[0]["properties"]["boat_ramp_type2"] == "Unsealed Ramp"
    for args in (("absent",), ("--kind", "bogus"), ("--page", "0"), ("--page", "2"),
                 ("--bbox", "inf,-21,117,-20"), ("Cottesloe", "--kind", "unsealed")):
        assert run(*args)["error"]["code"] == 2
    many = copy.deepcopy(sample)
    for n in range(20):
        row = copy.deepcopy(sample[0]["features"][0])
        row["attributes"]["objectid"] = n + 200
        many[0]["features"].append(row)
    second = run("--page", "2", data=many)
    assert second["meta"]["paging_finished"] and [r["objectid"] for r in second["results"]] == [219]
    assert run(data=many)["meta"]["next_page"] == 2
    for changes in ({"objectid": 1}, {"boat_ramp_type1": "Unsealed Ramp"}, {"carparks": -1}):
        changed = copy.deepcopy(sample)
        changed[0]["features"][0]["attributes"].update(changes)
        assert run(data=changed)["error"]["code"] == 6
    changed = copy.deepcopy(sample)
    del changed[1]["features"][0]["attributes"]["boat_ramps"]
    assert run(data=changed)["error"]["code"] == 6
    for changes in ({"error": {}}, {"exceededTransferLimit": True}, {"features": []}):
        assert run(data=[*sample[:2], dict(sample[2], **changes)])["error"]["code"] == 6
    assert run(extra=1)["error"]["code"] == 6
    assert run(error=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert run(error=cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    limited = run(error=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert limited["error"]["retry_after"] == "20" and limited["results"] == []


if __name__ == "__main__":
    from contract_test import audit_skill
    audit = audit_skill(ROOT)
    check_ramps()
    audit["checks"].append("launch_points")
    print(json.dumps(audit))
    sys.exit(0 if audit["ok"] else 1)
