#!/usr/bin/env python3
"""Verify a NSW zone and a live planning map query."""
import json
from datetime import date
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/mixed.geojson").read_text())


def fixtures():
    features, updated = cli.validate(SAMPLE, [32416], date(2026, 12, 23), True)
    assert updated.isoformat() == "2026-12-18"
    assert features[0]["properties"]["LAY_CLASS"] == "Mixed Use"
    assert features[0]["properties"]["SYM_CODE"] == "MU1"
    assert features[0]["properties"]["COMMENCED_DATE_UTC"] == "2023-04-26"


def main():
    fixtures()
    print("[PASS] fixture zone, instrument and date")
    data = cli.lookup(["--point", "151.207", "-33.873", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["paging_complete"] and data["meta"]["total"] > 0
    assert all(r["CURRENCY_DATE_UTC"] and r["LAY_CLASS"] for r in data["results"])
    print("[PASS] live map", data["meta"]["latest_data"], [r["LAY_CLASS"] for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
