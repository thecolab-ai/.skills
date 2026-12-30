#!/usr/bin/env python3
"""Verify Nelson car park."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()

def check_fixture():
    data = cli.parse(SAMPLE, "")
    first = data["results"][0]
    assert first["spaces"] == [21, 15] and first["mobility_parks"] == [0]
    assert first["entrances"] == ["West", "South"] and "market" in first["notes"]
    assert data["meta"]["dated_notice"] == "December 2024 promotion"
    assert data["meta"]["alternative_free_areas"] == ["South Street"]
    assert data["meta"]["latest_data"].endswith("+13:00")
    assert data["meta"]["total"] == 2 and not data["meta"]["partial"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture Nelson car parks")
    run = subprocess.run([sys.executable, cli.__file__, "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) >= 1
        print("[PASS] live Nelson car parks", data["meta"]["returned"], data["meta"]["retrieved_at"])
