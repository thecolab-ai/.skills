#!/usr/bin/env python3
"""Check spatial queries, failure cases and local matching offline."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, check_fixture
from contract_test import audit_skill


class Clock(cli.datetime):
    @classmethod
    def now(cls, tz):
        return NOW


def run(argv, replies, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), patch.object(cli, "request", side_effect=replies) as get, redirect_stdout(out):
        assert cli.main(argv) == expected, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.LAYER
    if expected:
        assert data["results"] == [] and data["error"]["code"] == expected
    return data, [c.args[0] for c in get.call_args_list]


def checks():
    replies = [{"count": 2}, SAMPLE]
    data, _ = run(["--road", "example", "--json"], replies)
    assert len(data["results"]) == 2 and data["meta"]["paging_complete"]
    box = ["--bbox", "173,-42,174,-41", "--format", "geojson"]
    data, calls = run(box + ["--road", "EAST"], replies)
    assert all(c["spatialRel"] == "esriSpatialRelIntersects" and c["inSR"] == 4326 for c in calls)
    assert data["type"] == "FeatureCollection" and len(data["features"]) == 1
    assert data["features"][0]["properties"]["restriction"] == "Road Closed"
    assert data["features"][0]["geometry"] == SAMPLE["features"][1]["geometry"]
    run(["--road", "unknown", "--json"], replies, 2)
    run(["--road", " ", "--json"], [], 2)
    run(["--bbox", "1,2,0,1", "--json"], [], 2)
    run(box, [{"count": 0}], 2)
    for bad in ([{"count": 0}], [{"count": 3}, SAMPLE], [{"count": 501}],
                [{"count": 2}, dict(SAMPLE, exceededTransferLimit=True)], [{"error": {"code": 400}}]):
        run(["--json"], bad, 6)
    for key, value in (("UpdatedDate_UTC", "20261223073507.1234567"), ("UpdatedDate_UTC", "20261223113507"),
                       ("Date", "31/02/2026"), ("Status", ""), ("Location", None)):
        sample = deepcopy(SAMPLE)
        sample["features"][0]["properties"][key] = value
        run(["--json"], [{"count": 2}, sample], 6)
    sample = deepcopy(SAMPLE)
    sample["features"][0]["geometry"]["coordinates"].pop()
    run(box, [{"count": 2}, sample], 6)
    sample = deepcopy(SAMPLE)
    del sample["features"][0]["properties"]["Notes"]
    run(["--json"], [{"count": 2}, sample], 6)
    run(["--json"], [cli.nzfetch.Blocked("403")], 4)
    run(["--json"], [cli.nzfetch.FetchError("timeout")], 5)
    limited, _ = run(box, [cli.nzfetch.RateLimited("HTTP 429", retry_after="15")], 4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
