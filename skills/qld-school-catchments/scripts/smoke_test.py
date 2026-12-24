#!/usr/bin/env python3
"""Verify a Brisbane polygon and a live Cairns senior school query."""
import json
from datetime import date
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/primary.geojson").read_text())


def fixtures():
    features, updated = cli.validate(SAMPLE, [643], date(2026, 12, 23))
    assert updated.isoformat() == "2026-07-22"
    assert features[0]["properties"]["centre_code"] == "0207"
    assert features[0]["properties"]["centre_name"] == "Brisbane Central SS"
    assert features[0]["geometry"]["type"] == "Polygon"


def main():
    fixtures()
    print("[PASS] fixture primary polygon, code and currency")
    data = cli.lookup(["senior", "--point", "145.772", "-16.923", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["paging_complete"] and data["meta"]["total"] > 0
    assert all(r["centre_name"] and r["centre_code"] for r in data["results"])
    print("[PASS] live senior", data["meta"]["latest_data"], [r["centre_name"] for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
