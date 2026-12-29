#!/usr/bin/env python3
"""Check listing shape and current ACT page."""
from datetime import datetime
import json
from pathlib import Path

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
NOW = datetime(2026, 12, 24, 1, 32)


def fixture():
    rows, meta = cli.parse(PAGE, NOW)
    assert meta["total"] == 3 and not meta["partial"] and meta["latest_data"] is None
    assert meta["generated_local"] == "2026-12-24T01:30:00"
    assert rows[0]["breed"] == "Hound X" and rows[0]["sex"] == "Female"
    assert rows[1]["age"] == "9 months old" and rows[1]["profile"].endswith("/exampleb")
    assert rows[2]["size"] == "Extra large (45kg+)"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture listings and count")
    doc = cli.lookup([])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    if doc["meta"]["total"] == 0:
        assert not doc["results"] and "No dogs listed" in doc["meta"]["warning"]
    else:
        assert doc["results"] and all(r["breed"] and r["age"] and r["profile"] for r in doc["results"])
    print("[PASS] live dogs", doc["meta"]["total"], "skipped", doc["meta"]["skipped_count"])
