#!/usr/bin/env python3
"""Check a trimmed ACT forecast and a live request."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/forecast.html").read_text()


def fixture_checks():
    rows = cli.parse(SAMPLE, date(2026, 12, 24))
    assert rows[0] == {"date": "2026-12-24", "fire_danger": "Moderate"}
    assert rows[1] == {"date": "2026-12-25", "fire_danger": "High"}
    assert rows[-1]["date"] == "2026-12-27"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture calendar and ratings")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            raise SystemExit(data["error"]["message"])
    else:
        assert data["meta"]["returned"] == 4 and len(data["results"]) == 4
        print("[PASS] live", data["results"][0], data["meta"]["forecast_end"])
