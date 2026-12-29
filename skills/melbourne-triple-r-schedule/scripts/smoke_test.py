#!/usr/bin/env python3
"""Verify overnight times and check one complete live schedule."""
from datetime import date
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/schedule.html").read_text()
DAY = "2026-12-25"


def fixture():
    doc = cli.parse(PAGE, date.fromisoformat(DAY), {})
    assert [r["title"] for r in doc["results"]] == ["Breakfasters", "On The Blower", "Graveyard Shift"]
    assert doc["results"][-1]["end"] == "2026-12-26T06:00:00+11:00"
    assert doc["meta"]["partial"] and doc["meta"]["coverage_gap"]


def main():
    fixture()
    print("[PASS] fixture overnight, badge and gap")
    doc = cli.lookup([DAY])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert len(doc["results"]) == m["returned"] == m["total"] - m["skipped_count"]
    assert doc["results"] or (m["total"] == 0 and m["coverage_gap"] and "No slots listed" in m["note"])
    assert m["latest_data"] == DAY and m["paging_complete"]
    print("[PASS] live", m["returned"], "of", m["total"], "partial", m["partial"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
