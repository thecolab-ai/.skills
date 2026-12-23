#!/usr/bin/env python3
"""Check a trimmed sample and the live directory."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, 10, 5, tzinfo=timezone.utc)


def page(rows, total=None):
    return {"results": rows, "total_count": len(rows) if total is None else total}


def fixture(*args, pages=None):
    replies = pages if pages is not None else [page(SAMPLE[args[0]])]
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies):
        return cli.read(args, NOW)


def check_fixture():
    sensors = fixture("sensors", "central")
    assert [r["location_id"] for r in sensors["results"]] == [3]
    hourly = fixture("hourly", "3", "2026-12-20")
    assert hourly["meta"]["partial"] and hourly["results"][0]["pedestriancount"] == 1962
    minute = fixture("recent", "3")
    assert minute["meta"]["partial"] and minute["meta"]["latest_data"] == "2026-12-23T21:04:00+11:00"
    assert minute["results"][-1]["total_of_directions"] == 22


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture sensor search and hourly and minute readings")
    result = cli.read(["sensors"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network error", error)
        else:
            print("[FAIL]", error)
            raise SystemExit(1)
    else:
        assert result["meta"]["total"] == len(result["results"]) > 0
        print("[PASS] live directory", result["meta"]["total"], "sensors")
