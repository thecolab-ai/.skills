#!/usr/bin/env python3
"""Verify separate waterway entries and the live NSW schedule."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/schedule.html").read_text(encoding="utf-8")
TODAY = date(2026, 12, 24)


def fixtures():
    rows, skipped, year, intro, ocean = cli.parse(PAGE, TODAY)
    assert not skipped and len(rows) == 4 and year == "2026"
    assert "inland waters" in intro and "20 metres" in ocean
    assert len(rows[0]["documents"]) == 2 and "Section 37" in rows[0]["documents"][1]["label"]
    assert "October 2025" in rows[0]["boundary"] and "31°" in rows[0]["boundary"]
    assert rows[1]["water"] == rows[2]["water"] == "Manning River"
    assert len(rows[1]["documents"]) == 1 and not rows[2]["documents"]
    assert "Harrington Swimming Lagoon" in rows[2]["boundary"]


def main():
    fixtures()
    print("[PASS] fixture: repeated headings, amendments, links and statewide text")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert not data["meta"]["partial"] and data["meta"]["total"] == len(data["results"])
    assert any(r["water"] == "Port Jackson" and r["documents"] for r in data["results"])
    print("[PASS] live", len(data["results"]), "sections")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
