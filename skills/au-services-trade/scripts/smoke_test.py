#!/usr/bin/env python3
"""Read all partner rows in both services workbooks."""
from datetime import date
import json
from pathlib import Path

import cli


if __name__ == "__main__":
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    assert cli.latest(sample["index"], date(2026, 7, 1), 5, "Credits")[1] == "2025"
    print("[PASS] fixture calendar year")
    for direction in cli.FLOWS:
        doc = cli.lookup([direction])
        if "error" in doc:
            skip = doc["error"]["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
            raise SystemExit(0 if skip else 1)
        assert not doc["meta"]["partial"] and len({r["sheet"] for r in doc["results"]}) == 13
        print("[PASS]", direction, doc["meta"]["latest_data"], doc["meta"]["total"], "source rows")
