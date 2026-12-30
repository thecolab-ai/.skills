#!/usr/bin/env python3
"""Verify programme."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
DETAIL = (Path(__file__).resolve().parents[1] / "tests/fixtures/detail.html").read_text()


def check_fixture():
    shows, notices, hours, skipped = cli.programme(SAMPLE, datetime(2026, 12, 24).date())
    assert notices == ["Summer closure"] and "weekdays" in hours
    assert shows[0]["label"] == "Early Bird" and shows[0]["first_date"] == "2027-09-16"
    row = cli.details(DETAIL, shows[0], skipped)
    assert not skipped
    assert row["tickets"][1] == dict(ticket="Under 2", price="$0", condition=None)
    assert row["tickets"][0]["condition"] == "per person"
    assert row["times"][1] == dict(label="Saturday", time="8pm")
    assert row["fee_note"] == "Service fees apply" and row["duration"] == "1 hour"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture Nelson theatre programme and ticket tiers")
    run = subprocess.run([sys.executable, cli.__file__, "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"] >= 1
        print("[PASS] live Nelson theatre", data["meta"]["latest_data"], "skipped", data["meta"]["skipped"])
