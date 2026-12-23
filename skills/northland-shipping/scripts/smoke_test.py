#!/usr/bin/env python3
"""Verify both table layouts before fetching the live port schedule."""
from datetime import date
from pathlib import Path

import cli


def fixture():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/schedule.html").read_text(encoding="utf-8")
    first, second = cli.parse(body, date(2026, 12, 23))
    assert first["agent"] == "A & B" and first["pilot_on_board"] is None
    assert second["berth"] is None and second["pilot_on_board"] == "2027-01-02T05:30"
    return body


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture port sections and blank cells")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert {r["section"] for r in result["results"]} == set(cli.SECTIONS.values())
        assert len(result["results"]) == result["meta"]["listed"]
        print("[PASS] live harbour calls", len(result["results"]))
