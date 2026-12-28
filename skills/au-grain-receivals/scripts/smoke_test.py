#!/usr/bin/env python3
"""Check an example and the latest report."""
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


if __name__ == "__main__":
    info = cli.latest(SAMPLE["index"], date(2026, 12, 23))
    rows, meta = cli.receivals(SAMPLE["report"], *info)
    assert rows[-1]["season_total_tonnes"] == 4000 and not meta["partial"]
    print("[PASS] fixture totals")
    doc = cli.lookup([])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not doc["meta"]["partial"]
    print("[PASS]", doc["meta"]["latest_data"], doc["meta"]["returned"], "verified rows")
