#!/usr/bin/env python3
"""Check annual budget dollar and GDP share tables."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (ROOT / "paper.html").read_text(encoding="utf-8")


def check_fixtures():
    sources = {}
    for basis, total in (("cash", 798098), ("accrual", 815328)):
        url, budget, caption = cli.paper(PAGE, basis, date(2026, 12, 23))
        assert basis in caption and url.endswith(".csv") and budget == "2026-27"
        sources[basis] = (ROOT / f"{basis}.csv").read_text(encoding="utf-8")
        rows, estimate, skipped = cli.read_csv(sources[basis], basis, budget, "2026-27")
        assert not skipped and estimate and len(rows) == 29 and rows[-1]["aud_millions"] == total
        shares = (ROOT / f"{basis}-gdp.csv").read_text(encoding="utf-8")
        rows, estimate, skipped = cli.read_csv(shares, basis, budget, "2026-27", gdp=True)
        assert not skipped and estimate and len(rows) == 17
        assert rows[-1]["percent_gdp"] == (25.8 if basis == "cash" else 26.3)
    return sources


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture annual cash receipts and accrual revenue")
    data = cli.lookup(["cash", "2026-27"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"] == 29
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["caption"])
