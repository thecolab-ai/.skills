#!/usr/bin/env python3
"""Check all four fixture categories and the live stop index."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/stops.json").read_text())


def fixtures():
    rows = [cli.record(f) for f in SAMPLE]
    assert len(rows) == 4 and {r["stop_type"] for r in rows} == set(cli.TYPES.values())
    assert rows[-1]["name"] == "Gungahlin Place Platform 1"
    assert rows[0]["wheelchair_boarding"] is None
    print("[PASS] fixture categories, stop and blank boarding field")


if __name__ == "__main__":
    fixtures()
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    print("[PASS] live stop count", result["meta"]["total"])
