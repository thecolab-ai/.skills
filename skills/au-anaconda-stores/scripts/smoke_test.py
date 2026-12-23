#!/usr/bin/env python3
"""Check a trimmed pair of fixtures and one live store."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "tests/fixtures/stores.xml").read_text(encoding="utf-8")
PAGE = (ROOT / "tests/fixtures/store.html").read_text(encoding="utf-8")


def fixture():
    rows = cli.directory(INDEX)
    assert len(rows) == 1 and rows[0]["place"] == "test place"
    data = cli.detail(PAGE, rows[0])
    assert data["standard_hours"]["Thu"] == "8:30am to 9:00pm"
    assert data["services"] == ["Gas Filling", "Click & Collect"]
    first, last = data["special_hours"]
    assert first["hours"] == "Closed"
    assert last["date_label"] == "Friday, January 1"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture store, supplier exclusion and two special hours tables")
    result = cli.run(["--store", "a001"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    row, = result["results"]
    assert row["code"] == "a001" and len(row["standard_hours"]) == 7
    print("[PASS] live branch and weekly trading hours")
