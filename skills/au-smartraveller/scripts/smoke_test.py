#!/usr/bin/env python3
"""Verify the public directory against the DFAT export."""
from datetime import date
import json
from pathlib import Path

import cli

if __name__ == "__main__":
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    row = cli.record(sample[1], ("Example & Co", "Asia", "Do not travel", "03 Dec 2026"), date(2026, 12, 23))
    assert row["updated"] == "2026-12-03"
    print("[PASS] fixture")
    data = cli.lookup(["New Zealand"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not data["meta"]["partial"] and data["results"][0]["destination"] == "New Zealand"
    print("[PASS] live", data["meta"]["verified"], "destinations")
