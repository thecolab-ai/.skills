#!/usr/bin/env python3
"""Check student and half-day units, then the live table."""
from datetime import date
from pathlib import Path
import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FILES / "table.html").read_text()
CSV = (FILES / "attendance.csv").read_text()


def fixture():
    stamp, latest, count = cli.release(PAGE, date(2026, 12, 1))
    groups, codes = cli.table(CSV, latest, count)
    assert stamp == "2026-11" and count == 24 and len(codes) == 2
    nz = groups[latest]["New Zealand"]
    assert nz[cli.BANDS[0], "Percentage"]["value"] == 52.3
    assert nz[cli.HALVES[0], "Percentage"]["unit"] == "% of student half-days"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"]
    if not data["results"]:
        assert data["meta"]["partial"] and data["meta"]["source_points"] == 0
    else:
        assert data["meta"]["total"] > 1
    print("[PASS] live: areas", data["meta"]["total"], "source observations", data["meta"]["source_points"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
