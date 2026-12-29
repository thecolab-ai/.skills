#!/usr/bin/env python3
"""Check the tariff against the separate short stay guidelines offline."""
from datetime import datetime, timezone
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
GUIDE = (FIX / "parking-guidelines.html").read_text(encoding="utf-8")
RATES = (FIX / "new-parking-charges.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)


def check():
    checks, rules, _ = cli.guidelines(GUIDE, NOW)
    rows, skipped, total, year, date, _, note = cli.prices(RATES, NOW, checks)
    assert total == len(rows) == 8 and not skipped
    assert year == "2026/2027" and date == "2026-07-01"
    assert rows[1]["duration"] == "30-45 minutes" and rows[1]["amount"] == "$6.50"
    assert rows[5]["guideline"] == "4hsr to 24hrs: $32.00"
    assert rows[-1]["amount"] == "$134.00" and rows[-1]["guideline"] is None
    assert "completed transactions" in note and "10 minutes" in rules[2]


if __name__ == "__main__":
    check()
    print("PASS tariff, guidelines and conditions")
