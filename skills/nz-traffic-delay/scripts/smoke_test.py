#!/usr/bin/env python3
"""Check a trimmed response and all historical authority codes."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/delay.json").read_text())
CODES = {"001", "021", "026"}


def fixtures():
    with patch.object(cli, "CODES", CODES):
        first, zero, missing = cli.parse(SAMPLE)
    assert first["total_delay_hours"] == 100.25 and first["delay_per_km_sec"] == 4.5
    assert zero["delay_per_km_sec"] == 0 and missing["delay_per_km_sec"] is None


def main():
    fixtures()
    print("[PASS] fixture missing values distinct from zero")
    data = cli.read([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"]) == 67 and data["meta"]["paging_complete"]
    print("[PASS] live 67 district and city rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
