#!/usr/bin/env python3
"""Check historical and overlapping records before a live register lookup."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/zones.json").read_text())
IDS = {"objectIds": [38746722, 38706158]}
LAYER = {"editingInfo": {"dataLastEditDate": 1798011182233}}
NOW = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)
POINT = ["--point", "174.7633,-36.8485"]


def fixtures():
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[LAYER, IDS, SAMPLE]), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = NOW
        data = cli.read(POINT)
    assert data["meta"]["latest_data"] == "2026-12-23T07:33:02.233000Z"
    assert data["meta"]["record_count"] == 2
    first, old = data["results"]
    assert first["speedLimitZoneValue"] == "30" and first["whenIneffective"] is None
    assert old["dates_utc"]["speedLimitZoneEndDate"] == "2025-12-18T01:00:00Z"
    assert old["dates_utc"]["whenIneffective"] == "2025-06-16T12:00:00Z"


def main():
    fixtures()
    print("[PASS] fixture register dates and overlapping records")
    result = cli.read(POINT)
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = result["meta"]
    assert meta["paging_complete"] and meta["geometry_count"] == len(result["results"]) > 0
    assert meta["record_count"] > 0
    print("[PASS] live NSLR records", meta["record_count"], "edited", meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
