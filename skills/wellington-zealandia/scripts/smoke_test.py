#!/usr/bin/env python3
"""Exercise all synthetic fixtures and read one public page."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    data = {k: cli.parse(v, k) for k, v in SAMPLES.items()}
    assert data["tracks"]["results"][0] == dict(track_group="Sample A and B", listed_status="Limited")
    assert data["hours"]["meta"]["days"] == "Example weekdays"
    assert data["admission"]["results"][-1]["international_visitors"] == "$4.00"
    assert data["shuttle"]["results"][1]["departures"] == ["1:00 pm"]
    assert data["shuttle"]["results"][2]["note"] == "Sample B"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture tracks, hours, prices and shuttle columns")
    run = subprocess.run([sys.executable, cli.__file__, "tracks", "--json"], capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"]) > 0
        print(f"[PASS] live {len(data['results'])} track groups")
