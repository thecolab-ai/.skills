#!/usr/bin/env python3
"""Check point decoding offline and all eight public categories live."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

if __name__ == "__main__":
    assert cli.record(SAMPLE["features"][0], ["Boat Ramp"])["location"] == "Western side"
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert {r["category"] for r in data["results"]} <= set(cli.KINDS.values())
    assert len(data["results"]) == data["meta"]["listed"]
    print("[PASS] facilities", data["meta"]["total"], data["meta"]["latest_data"])
