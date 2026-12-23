#!/usr/bin/env python3
"""Sample the Adelaide vehicle feed using a broad local bounding box."""
import argparse
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/vehicles.txt").read_text()
NOW = 1798029396
ARGS = argparse.Namespace(bbox=(137, -36, 140, -34), route=None, trip_id=None, format="json")


def fixtures():
    first, second = cli.parse(SAMPLE, ARGS, NOW, {})["results"]
    assert first["measured_at"] == "2026-12-23T23:06:14+10:30"
    assert first["occupancy_status"] == "EMPTY" and first["age_seconds"] == 22
    assert second["occupancy_status"] is None and second["route_id"] == "281"
    header = SAMPLE.split("entity {", 1)[0]
    empty = cli.parse(header, ARGS, NOW, {})
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    print("[PASS] fixture observed and missing occupancy, empty full dataset")


if __name__ == "__main__":
    fixtures()
    data = cli.run(["--bbox", "137,-36,140,-34", "--json"])
    meta = data["meta"]
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert 0 <= meta["feed_age_seconds"] <= cli.MAX_AGE
    assert meta["returned"] == len(data["results"])
    assert meta["skipped_count"] == len(meta["skipped_ids"])
    assert (meta["returned"] + meta["stale_excluded"] + meta["outside_region_excluded"]
            + meta["skipped_count"] == meta["total"])
    assert all(0 <= r["age_seconds"] <= 90 for r in data["results"])
    print("[PASS] live positions", meta["latest_data"], meta["returned"], "of", meta["total"])
