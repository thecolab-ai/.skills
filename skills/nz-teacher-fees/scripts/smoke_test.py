#!/usr/bin/env python3
"""Check fee pairings offline and the live renewal category."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "schedule.html").read_text()


def fixtures():
    rows, meta = cli.parse(PAGE, date(2026, 1, 1))
    assert meta["table_one_from"] == "2024-07-01" and meta["table_one_to"] == "2027-06-30"
    assert len(rows) == 10 and rows[4]["charge"] == "Test (LAT) two years"
    assert rows[4]["total_nzd_incl_gst"] == "20.11" and rows[7]["table"] == 2


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture durations and period")
    out = cli.run(["--search", "renew"])
    if "error" in out:
        code = out["error"]["code"]
        print("[SKIP] upstream unavailable" if code in (4, 5) else "[FAIL] fee table changed")
        raise SystemExit(0 if code in (4, 5) else 1)
    assert out["results"] and out["results"][0]["table"] == 1
    assert out["meta"]["table_two_funding"] and out["meta"]["table_one_funding"]
    print("[PASS] live renewal and funding statements")
