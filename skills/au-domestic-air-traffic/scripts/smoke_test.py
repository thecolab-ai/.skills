#!/usr/bin/env python3
"""Check real source rows offline, then one live city-pair report."""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import cli

FOLDER = Path(__file__).resolve().parents[1] / "tests/fixtures"
SAMPLE = (FOLDER / "routes.csv").read_text()
NATIONAL = (FOLDER / "national.csv").read_text()


def fixtures():
    now = date(2026, 12, 1)
    latest, rows = cli.parse(SAMPLE, "routes", "2026-07", now)
    assert latest == "2026-07" and len(rows) == 2
    assert rows[("melbourne", "sydney")]["passenger_trips"] == 665376
    _, older = cli.parse(SAMPLE, "routes", "1984-10", now)
    assert "above 100%" in older[("cairns", "sydney")]["warnings"][0]
    _, repeated = cli.parse(SAMPLE, "routes", "2025-11", now)
    assert len(repeated) == 1 and repeated[("adelaide", "hobart")]["source_rows"] == 2
    assert len(repeated[("adelaide", "hobart")]["warnings"]) == 2
    _, national = cli.parse(NATIONAL, "national", "2026-07", now)
    assert national[()]["available_seat_km"] == 7902059803 and national[()]["aircraft_trips"] == 52146


def main():
    fixtures()
    print("[PASS] fixture months, repeated routes, high load and industry totals")
    probe = subprocess.run([sys.executable, cli.__file__, "routes", "--month", "2026-07", "--city",
                            "Brisbane", "--json"], capture_output=True, timeout=40, text=True)
    data = json.loads(probe.stdout)
    if probe.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if probe.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] > 1 and data["meta"]["paging_complete"]
    assert all(r["month"] == "2026-07" and "BRISBANE" in (r["city1"], r["city2"]) for r in rows)
    assert any(r["city2"] == "SYDNEY" and r["passenger_trips"] == 384454 for r in rows)
    print("[PASS] live Brisbane city pairs", len(rows), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
