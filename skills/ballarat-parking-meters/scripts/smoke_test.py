#!/usr/bin/env python3
"""Check a trimmed meter sample and the live inventory."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
INFO = {"dataset_id": "realtime1", "metas": {"default": {
    "title": "Parking Meters", "modified": "2026-12-23T15:15:35+00:00", "records_count": len(SAMPLE)}}}


def fixture(*args, rows=SAMPLE, info=INFO):
    with patch.object(cli, "get", side_effect=[info, rows]):
        return cli.read(args)


def check_fixture():
    data = fixture("--meter", "dv01")
    assert data["meta"]["returned"] == 1 and data["results"][0]["payment"] == "Tap Only"
    assert fixture("--meter", "36296")["results"] == data["results"]
    data = fixture("--payment", "coin and/or TAP", "--format", "geojson")
    point, = data["features"]
    assert point["properties"]["name"] == "DW07"
    assert point["geometry"]["coordinates"] == [143.8530016879, -37.5622390735]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture meter IDs, payments and coordinates")
    data = cli.read(["--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        meta = data["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        assert data["results"] and all(r["name"] for r in data["results"])
        print("[PASS] live inventory", meta["returned"], "meters,", meta["skipped_count"], "skipped")
