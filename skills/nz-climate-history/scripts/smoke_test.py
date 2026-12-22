#!/usr/bin/env python3
"""Offline fixtures plus bounded live probes. The hourly probe downloads one file of about 6 MB."""
import json
import subprocess
import sys
from pathlib import Path

from fixture_checks import check_all


def main() -> int:
    for name in check_all():
        print(f"[PASS] fixture {name}")
    script = Path(__file__).with_name("cli.py")
    cases = [
        ("stations", ["stations", "--search", "auckland"]),
        ("daily", ["daily", "--station", "NZM00093110", "--from", "2023-01-20", "--to", "2023-02-05"]),
        ("hourly", ["hourly", "--station", "NZM00093831", "--from", "2025-07-01", "--to", "2025-07-02"]),
    ]
    for label, arguments in cases:
        try:
            done = subprocess.run([sys.executable, str(script), *arguments, "--json"],
                                  capture_output=True, text=True, timeout=75, check=False)
        except subprocess.TimeoutExpired:
            print(f"[SKIP] {label}: network error: command timed out")
            continue
        payload = json.loads(done.stdout)
        if done.returncode in {4, 5}:
            print(f"[SKIP] {label}: {payload['error']['message']}")
            continue
        if done.returncode:
            print(f"[FAIL] schema {label}: {payload}")
            return 1
        record = payload["results"][0]
        assert payload["meta"]["latest_data"] and payload["meta"]["retrieved_at"].endswith("Z")
        if label == "stations":
            assert {"daily", "hourly"} == {row["dataset"] for row in record["stations"]}
        elif label == "daily":
            assert record["coverage"]["days_in_range"] == 17 and len(record["days"]) == 17
            assert record["summary"]["rain_mm"]["reported_but_not_used"][0]["reported_value"] == 238.5
        else:
            assert record["coverage"]["hours_in_range"] == 48 and record["hours"]
        print(f"[PASS] live {label}: data to {payload['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
