#!/usr/bin/env python3
"""Check a synthetic visitor page and probe the public listings once."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    prices = cli.parse(SAMPLE, "prices")
    assert prices["results"][0]["price"] == "FREE"
    assert prices["results"][8]["price"] == "$8.50"
    assert prices["meta"]["visitor_note"].endswith("Caregivers & ID.")
    talks = cli.parse(SAMPLE, "talks")
    assert [r["time_local"] for r in talks["results"]] == ["09:45", "12:15", "13:30"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture tickets, conditions and talks")
    run = subprocess.run([sys.executable, cli.__file__, "prices", "--json"], capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["returned"] == len(data["results"]) == 14
        print("[PASS] live admission and membership listings")
