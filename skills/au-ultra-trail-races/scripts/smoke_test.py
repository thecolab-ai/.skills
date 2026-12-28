#!/usr/bin/env python3
"""Check event fields in a trimmed table and the annual calendar."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/calendar.html").read_text(encoding="utf-8")


def fixture():
    rows, skipped = cli.parse(PAGE, 2027)
    assert not skipped and len(rows) == 2
    west, east = rows
    assert west["start_date"] == "2027-01-16" and west["distances_or_durations"] == "10km, 25km, 100km"
    assert west["url"] == cli.BASE + "/event/sample-west"
    assert not east["venue"] and east["name"].endswith("& Hills - CANCELLED") and len(east["warnings"]) == 2


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture calendar including cancelled listing")
    data = cli.lookup(["2027"])
    assert data["results"] and not data["meta"]["skipped"], data.get("error", data["meta"])
    assert all(r["start_date"].startswith("2027-") for r in data["results"])
    print("[PASS] live 2027 table", data["meta"]["returned"])
