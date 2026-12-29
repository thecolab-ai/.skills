#!/usr/bin/env python3
"""Check trimmed timetable and fare markup, then a live timetable column."""
from pathlib import Path
from unittest.mock import patch
import cli


def fixture():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = [(root / name).read_text(encoding="utf-8") for name in ("times.html", "fares.html")]
    with patch.object(cli, "PORTS", {"auckland": 2, "waiheke": 2}), patch.object(cli, "datetime") as clock:
        clock.now.return_value.year = 2026
        rows, _ = cli.sailings(pages[0], "auckland", "tue-wed")
        assert len(rows) == 1 and rows[0]["time"] == "7:00 PM"
    with patch.object(cli, "FARES", [(h, n) for (h, _), n in zip(cli.FARES, [2, 1, 1])]):
        rows, _ = cli.fares(pages[1], "pass")
        assert len(rows) == 2 and rows[0]["prices"]["Total"] == "$6"
    return pages


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup(["times", "--from", "auckland", "--day", "sun-holidays"])
    if "error" in data:
        error = data["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert data["results"] and data["meta"]["season"]
        print("[PASS] Sunday and holiday departures", data["meta"]["total"])
