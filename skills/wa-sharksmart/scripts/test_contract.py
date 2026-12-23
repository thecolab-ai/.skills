#!/usr/bin/env python3
"""Offline SharkSmart map checks with invented reports in the public feed format."""
import copy
import json
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return datetime(2026, 1, 1, 11, tzinfo=cli.AWST).astimezone(tz)


def check_feed():
    fixture = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(*args, data=fixture, error=None):
        with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_json", return_value=data, side_effect=error):
            return cli.run(["activity", *args])

    result = run("--days", "1")
    assert result["meta"]["in_window"] == 2 and result["meta"]["feed_total"] == 3
    assert result["meta"]["latest_data"] == "2026-01-01T10:01:00+08:00"
    assert result["meta"]["source_url"].endswith("date_range=01")
    assert result["meta"]["retrieved_at"] == "2026-01-01T03:00:00Z"
    assert [r["kind"] for r in result["results"]] == ["detection", "sighting"]
    assert "09:30hrs" in result["results"][1]["message"]
    assert len(run("--location", "SAMPLE", "--kind", "detection")["results"]) == 2
    features = run("--bbox", "115,-33,115.5,-32", "--format", "geojson")["features"]
    assert len(features) == 2 and features[0]["geometry"] == {"type": "Point", "coordinates": [115, -33]}
    for args in (("--location", "missing"), ("--kind", "unknown"), ("--days", "2"), ("--bbox", "nan,0,1,1")):
        assert run(*args)["error"]["code"] == 2
    for data in ({"feed": []}, {}, dict(fixture, next="page2"), {"feed": fixture["feed"] * 2}):
        assert run(data=data)["error"]["code"] == 6
    for key, value in (("list", []), ("type", "other"), ("longitude", 0), ("timestamp", None)):
        bad = copy.deepcopy(fixture)
        bad["feed"][0][key] = value
        assert run(data=bad)["error"]["code"] == 6
    stale = copy.deepcopy(fixture)
    for group in stale["feed"]:
        group["timestamp"] -= 864000
        for _, details in group["list"]:
            details["timestamp"] -= 864000
    assert "stale" in run(data=stale)["error"]["message"]
    assert run(error=cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    assert run(error=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    limited = run(error=cli.nzfetch.RateLimited("limit", retry_after="15"))
    assert limited["error"]["retry_after"] == "15" and limited["results"] == []


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    check_feed()
    audit["checks"].append("sharksmart_feed")
    print(json.dumps(audit))
    sys.exit(0 if audit["ok"] else 1)
