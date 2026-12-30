#!/usr/bin/env python3
"""Verify a fixture and check the public map live."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T12:06:00+00:00")
DATA = {"objectIdFieldName": "OBJECTID", "features": SAMPLE["features"],
        "fields": [{"name": k, "type": "esriFieldType" + t} for k, t in cli.TYPES.items()]}


def check_fixture():
    assert cli.snapshot(SAMPLE["layer"], NOW).hour == 12
    (a, b), skipped = cli.parse(DATA, SAMPLE["ids"], NOW)
    assert not skipped
    assert a["planned_water_off"] == "2026-12-24T07:00:00+11:00" and a["estimated_shutdown_hours"] is None
    assert b["category"] == "completed" and b["actual_water_on"] is None
    print("[PASS] planned time and undated completion")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", data["error"]["message"])
        return 1
    assert len(data["results"]) + len(data["meta"].get("skipped_ids", [])) == data["meta"]["total_points"]
    if not data["results"]:
        assert "No mapped outages listed" in data["meta"]["notice"]
    assert all(r["request_id"] and r["category"] in cli.STATES for r in data["results"])
    print("[PASS] live map points", data["meta"]["total_points"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
