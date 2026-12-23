#!/usr/bin/env python3
"""Check real source rows offline, then one live network report."""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/otp.csv").read_text()


def fixtures():
    latest, rows = cli.parse(SAMPLE, None, date(2026, 12, 1))
    records = list(rows)
    assert latest == "2026-10" and len(records) == 6
    assert records[0]["airline"] == "Jetstar" and records[0]["cancellations"] == 24
    assert records[-1]["sectors_scheduled"] == 46314
    _, older = cli.parse(SAMPLE, "2005-04", date(2027, 5, 1))
    row = next(r for r in older if r["airline"] == "Jetstar")
    assert row["departures_delayed"] is None and row["warnings"]


def main():
    fixtures()
    print("[PASS] fixture months, counts and missing values")
    probe = subprocess.run([sys.executable, cli.__file__, "--json"], capture_output=True,
                           timeout=40, text=True)
    data = json.loads(probe.stdout)
    if probe.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if probe.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] > 1 and data["meta"]["complete"]
    assert all(r["month"] == data["meta"]["latest_data"] and r["route"] == cli.NETWORK for r in rows)
    assert any(r["airline"] == "All Airlines" and r["sectors_scheduled"] > 0 for r in rows)
    print("[PASS] live network rows", len(rows), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
