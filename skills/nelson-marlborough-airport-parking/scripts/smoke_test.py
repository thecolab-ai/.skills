#!/usr/bin/env python3
"""Check all rate layouts and probe the Nelson page."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    for airport, sample in SAMPLES.items():
        data = cli.parse(sample, airport)
        rows = data["results"]
        assert data["meta"]["effective_date"] is None and data["meta"]["currency"] == "NZD"
        assert data["meta"]["total"] == len(rows) and data["meta"]["paging_complete"]
        assert data["meta"]["source_url"] == cli.SOURCES[airport][1]
        if airport == "nelson":
            assert len(rows) == 6 and rows[1]["rate"] == "$9"
            assert rows[-1] == dict(car_park="Long Stay Parking", duration="Day 5 onwards", rate="$11 per day")
        else:
            assert len(rows) == 12 and rows[5]["rate"] == "$2"
            assert rows[6] == dict(car_park="Short-term", duration="Maximum daily charge (per 24 hrs)", rate="$26")
            assert rows[11] == dict(car_park="Long-term", duration="Maximum weekly rate", rate="$98")


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture rate bands and car parks")
    run = subprocess.run([sys.executable, cli.__file__, "nelson", "--json"],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 6
        print("[PASS] live", "Nelson", data["meta"]["total"], "rates")
