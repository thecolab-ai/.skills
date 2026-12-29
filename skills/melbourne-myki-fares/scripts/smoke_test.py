#!/usr/bin/env python3
"""Check both myki products and the notice."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
FARES = (ROOT / "fares.html").read_text()
CHANGE = (ROOT / "change.html").read_text()


def fixtures():
    rows, notes, stamp = cli.fares(FARES)
    assert len(rows) == 8 and stamp.startswith("2026-12-16")
    assert rows[3]["rates"]["Free Tram Zone"] == "Free"
    assert rows[3]["rates"]["Weekend / daily cap"] == "$2.00"
    assert rows[5]["rates"]["Zone 2"] == "$9.00" and "325 days" in notes[cli.PASS]
    notice = cli.announcement(CHANGE, rows, date(2027, 1, 1))
    assert not notice["change_date_reached"] and not notice["zone_1_2_and_caps_match_notice"]
    assert cli.announcement(CHANGE, rows, date(2027, 1, 2))["change_date_reached"]
    print("[PASS] myki fixtures and change date")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["money"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == 8 and len(result["results"]) == 4
    print("[PASS] both pages and eight live fare rows")
