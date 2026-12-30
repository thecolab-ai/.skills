#!/usr/bin/env python3
"""Check the practice and fee-table join offline and live."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
DIRECTORY = (ROOT / "clinic.html").read_text()
FEES = (ROOT / "fees.html").read_text()


def fixture():
    row, = cli.parse(DIRECTORY, FEES)
    assert row["enrolment"] == "limited" and row["restriction"] == "Example area only"
    assert row["fees"]["without_csc"]["18-24"] == "50.00"
    assert row["fees"]["with_csc"]["18-24"] == "$15.00"


def main():
    fixture()
    print("[PASS] fixture fee join")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert data["results"] and all(len(r["fees"]) == 2 for r in data["results"])
    print("[PASS] live GP directory", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
