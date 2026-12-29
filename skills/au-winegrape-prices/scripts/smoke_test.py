#!/usr/bin/env python3
"""Verify the download link and check the visible purchase table."""
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


if __name__ == "__main__":
    assert cli.latest(SAMPLE["index"], date(2026, 12, 1))[1] == range(2019, 2027)
    print("[PASS] fixture report years")
    doc = cli.lookup(["Barossa Valley", "Shiraz"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not doc["meta"]["skipped"] and doc["results"]
    print("[PASS]", doc["meta"]["latest_data"], doc["meta"]["total"], "source rows")
