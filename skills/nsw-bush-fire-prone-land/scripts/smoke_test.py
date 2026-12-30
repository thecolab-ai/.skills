#!/usr/bin/env python3
"""Verify a NSW buffer and a live planning map query."""
import json
from datetime import date
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/buffer.geojson").read_text())


def fixtures():
    features, updated, skipped = cli.validate(SAMPLE, [130430], date(2026, 12, 23), True)
    assert not skipped
    assert updated.isoformat() == "2023-08-15"
    assert features[0]["properties"]["d_Category"] == "Vegetation Buffer"
    assert features[0]["properties"]["stale"]


def main():
    fixtures()
    print("[PASS] fixture buffer, category and date")
    data = cli.lookup(["--point", "150.312", "-33.733", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"])
    if not data["results"]:
        assert "Coverage and category unknown" in data["meta"]["warning"]
        print("[PASS] live map returned no intersections")
        return 0
    assert all(r["updated_utc"] and r["d_Category"] for r in data["results"])
    print("[PASS] live map", data["meta"]["latest_data"], [r["d_Category"] for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
