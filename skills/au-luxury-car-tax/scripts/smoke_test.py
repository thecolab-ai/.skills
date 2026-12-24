#!/usr/bin/env python3
"""Check historical and recent ATO LCT rows and the transition."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures"
    rates, definitions = [(path / f"{n}.html").read_text(encoding="utf-8") for n in ("rates", "definitions")]
    today = date(2026, 12, 23)
    row, _ = cli.thresholds(rates, "2024-25", today)
    assert row["published_lct_rate"] == "33%" and row["other_vehicle_threshold_aud"] == "$80,567"
    rules, _ = cli.definition(definitions, today)
    assert "3.5 litres" in rules and "7 litres" in rules and "before 1 July 2025" in rules
    return rates, definitions


def main():
    check_fixtures()
    print("[PASS] fixture thresholds and changed definition")
    result = cli.lookup(["2026-27"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["results"][0]["financial_year"] == "2026-27" and result["meta"]["definitions"]["latest_data"]
    print("[PASS] live LCT thresholds and fuel efficiency rule", result["meta"]["total"], "years")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
