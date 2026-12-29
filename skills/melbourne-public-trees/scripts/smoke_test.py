#!/usr/bin/env python3
"""Check real inventory labels, dating caveats and one live tree lookup."""
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
CAT = SAMPLE["catalogue"]
PAGE = SAMPLE["records"]
ROWS = PAGE["results"]


def fixture():
    day = date(2025, 9, 22)
    a, b, c = [cli.tree(row, day, None, row["com_id"]) for row in ROWS]
    assert a["common_name"] == "London Plane" and "Pre-2003" in a["warnings"][0]
    assert b["scientific_name"] == "Schinus molle" and not b["warnings"]
    assert cli.feature(b)["geometry"]["coordinates"] == [144.92585958, -37.78896816]
    assert c["date_planted"] == "2025-12-08" and "unconfirmed" in c["warnings"][0]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture locations and date warnings")
    doc = cli.lookup(["--id", "1286315"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    row, = doc["results"]
    assert row["com_id"] == "1286315" and row["scientific_name"]
    print("[PASS] live tree", row["com_id"], row["scientific_name"], doc["meta"]["latest_data"])
