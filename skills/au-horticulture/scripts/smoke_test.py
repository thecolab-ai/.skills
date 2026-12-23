#!/usr/bin/env python3
"""Check the index and all five crop tables."""
from datetime import date
import json
from pathlib import Path

import cli


if __name__ == "__main__":
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    assert cli.latest(sample["index"], date(2026, 7, 1))[1] == "2024-25"
    print("[PASS] fixture financial year")
    doc = cli.lookup([])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not doc["meta"]["partial"] and {r["sheet"] for r in doc["results"]} == set(cli.TABLES)
    print("[PASS]", doc["meta"]["latest_data"], doc["meta"]["total"], "source rows")
