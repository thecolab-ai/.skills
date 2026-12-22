#!/usr/bin/env python3
"""Offline fixtures plus one bounded live request to each source."""
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from fixture_checks import check_all


def main() -> int:
    for name in check_all():
        print(f"[PASS] fixture {name}")
    script = Path(__file__).with_name("cli.py")
    point = ["--lat", "-40.98", "--lon", "175.64"]
    start = (date.today() - timedelta(days=30)).isoformat()
    cases = [
        ("forecast", ["forecast", *point, "--hours", "12"], "steps"),
        ("history", ["history", *point, "--from", start], "days"),
    ]
    for label, arguments, rows in cases:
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
        assert record[rows] and payload["meta"]["latest_data"] and payload["meta"]["retrieved_at"].endswith("Z")
        if label == "history":
            assert record["summary"]["rain_mm"]["days_with_data"] + record["summary"]["rain_mm"]["days_missing"] == len(record["days"])
        print(f"[PASS] live {label}: {len(record[rows])} rows, data to {payload['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
