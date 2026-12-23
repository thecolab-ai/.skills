#!/usr/bin/env python3
"""Check real source rows offline, then one live city-pair report."""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/city_pairs.csv").read_text()


def fixtures():
    latest, rows = cli.parse(SAMPLE, "2026-06", date(2026, 12, 1))
    assert latest == "2026-06" and len(rows) == 4
    assert rows[-1]["mail_in_tonnes"] == 0 and rows[-1]["passengers_out"] == 7904
    _, older = cli.parse(SAMPLE, "1985-01", date(2026, 12, 1))
    assert older[0]["freight_in_tonnes"] == 42.167 and older[0]["passengers_total"] == 2498


def main():
    fixtures()
    print("[PASS] fixture months, directions and totals")
    probe = subprocess.run([sys.executable, cli.__file__, "--month", "2026-06", "--foreign-port",
                            "Auckland", "--json"], capture_output=True, timeout=40, text=True)
    data = json.loads(probe.stdout)
    if probe.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if probe.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] > 1 and data["meta"]["paging_complete"]
    assert all(r["month"] == "2026-06" and r["foreign_port"] == "Auckland" for r in rows)
    assert any(r["australian_port"] == "Sydney" and r["passengers_total"] > 0 for r in rows)
    print("[PASS] live Auckland city pairs", len(rows), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
