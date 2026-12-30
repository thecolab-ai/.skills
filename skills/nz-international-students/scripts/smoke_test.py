#!/usr/bin/env python3
"""Check archived values and live coverage for the latest year."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text(encoding="utf-8")
RAW = (FIXTURES / "regions.xlsx").read_bytes()


def fixtures():
    _, year, stamp = cli.release(PAGE, date(2026, 12, 23))
    assert year == 2025 and stamp == "2026-06-11"
    table = cli.worksheet(RAW)
    rows, skipped, warnings = cli.select(table, year, year, "AUCKLAND")
    assert len(rows) == 11 and not skipped and not warnings
    assert rows[-1]["students"] == 48490 and rows[3]["students"] == 16510
    assert rows[6]["students"] == 8605 and rows[8]["students"] == 9020
    assert rows[6]["provider_type"] == rows[8]["provider_type"] and rows[6]["sector"] != rows[8]["sector"]
    earlier, _, _ = cli.select(table, year, 2024, "Total")
    assert earlier[-1]["students"] == 75595


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture provider groups and year selection")
    data = cli.lookup(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    meta = data["meta"]
    assert meta["returned"] == len(data["results"]) and not meta["skipped"]
    print("[PASS] live", meta["year"], meta["returned"], "counts", meta["warnings"])
