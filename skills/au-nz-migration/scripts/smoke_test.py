#!/usr/bin/env python3
"""Check all trans-Tasman observations."""
from datetime import datetime
import json
from pathlib import Path

import cli


if __name__ == "__main__":
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    period, _, item = cli.latest(sample["topic"], datetime(2026, 12, 23))
    assert len(cli.parse(sample["release"], item, period)[1]) == 12
    print("[PASS] fixture")
    doc = cli.lookup([])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not doc["meta"]["partial"] and len(doc["results"]) == doc["meta"]["total"]
    print("[PASS]", doc["meta"]["latest_data"], doc["meta"]["returned"], "observations")
