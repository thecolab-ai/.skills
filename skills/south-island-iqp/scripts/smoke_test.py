#!/usr/bin/env python3
"""Check register fixtures and one small live area without printing personal details."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
LIST = (FIXTURES / "list.html").read_text()
RECORD = (FIXTURES / "record.html").read_text()


def fixtures():
    assert cli.areas(LIST) == ["Example"]
    rows = cli.by_area(LIST, "Example")
    assert len(rows) == 2 and rows[1]["company"] is None
    assert rows[0]["company"] == "Test & Co" and rows[1]["system_codes"] == ["SS2.1", "SS15.A"]
    item = cli.by_number(RECORD, "990001")
    assert item["system_codes"] == rows[0]["system_codes"] == ["SS7", "P"]
    assert cli.by_area(RECORD, "Example") == [item]


if __name__ == "__main__":
    fixtures()
    print("[PASS] IQP register list, single result and record fixtures")
    data = cli.run(["--area", "Temuka"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP] upstream unavailable" if code in (4, 5) else "[FAIL] register changed")
        raise SystemExit(0 if code in (4, 5) else 1)
    assert data["results"] and all(r["area"].casefold() == "temuka" and r["system_codes"] for r in data["results"])
    print("[PASS] live area and system codes")
