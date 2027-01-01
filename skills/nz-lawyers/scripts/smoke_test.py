#!/usr/bin/env python3
"""Check one anonymous fixture and one public register search without printing names."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
SEARCH = (FIX / "search.html").read_text()
PROFILE = (FIX / "profile.html").read_text()


def fixtures():
    rows, total, size = cli.listing(SEARCH, "Example", 2)
    assert total == 3 and size == 2 and len(rows) == 1
    assert rows[0]["city"] is None and rows[0]["workplace"] is None
    data = cli.regulatory(PROFILE, rows[0]["name"], date(2026, 12, 1))
    assert data["issued"] == "2026-07-02" and data["expires"] == "2027-06-30"
    assert data["real_estate_services"].startswith("Does not")


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture lookup and regulatory dates")
    data = cli.run(["Lee"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP] upstream unavailable" if code in (4, 5) else "[FAIL] register changed")
        raise SystemExit(0 if code in (4, 5) else 1)
    assert data["meta"]["total"] >= len(data["results"]) > 0
    assert all(row["name"] and row["profile_url"].startswith(cli.BASE + "/register/") for row in data["results"])
    print("[PASS] live lookup links and total")
