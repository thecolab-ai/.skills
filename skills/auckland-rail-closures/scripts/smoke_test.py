#!/usr/bin/env python3
"""Check a trimmed two-month fixture and live AT notices."""
from datetime import date
from pathlib import Path
import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html"
    page = path.read_text()
    stamp, rows = cli.parse(page, date(2026, 12, 12))
    assert stamp == date(2026, 11, 4) and len(rows) == 4
    assert rows[-1]["dates"] == ["2027-01-30", "2027-01-31", "2027-02-01"]
    return page


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert len(data["results"]) == data["meta"]["listed"] > 0
        assert all(r["details"] and r["dates"] for r in data["results"])
        print("[PASS] live notices", data["meta"]["listed"], data["meta"]["latest_data"])
