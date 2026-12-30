#!/usr/bin/env python3
"""Check padded numbers offline and a small map box live."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

if __name__ == "__main__":
    assert cli.record(SAMPLE["features"][0])["number"] == "A10"
    print("[PASS] fixture")
    data = cli.lookup(["--bbox", "173.5288,-34.9863,173.5293,-34.9858"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["total"]
    print("[PASS] moorings", data["meta"]["total"], data["meta"]["latest_data"])
