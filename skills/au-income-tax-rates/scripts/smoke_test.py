#!/usr/bin/env python3
"""Check all three ATO fixture layouts and a bounded live schedule."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = {cat: (fixtures / f"{suffix}.html").read_text(encoding="utf-8")
             for cat, (suffix, *_) in cli.TABLES.items()}
    for cat, expected in [("resident", 5), ("foreign", 3), ("working-holiday", 4)]:
        rows, notes = cli.parse_page(pages[cat], cat, "2025–26", date(2026, 12, 23))
        assert notes["total"] == len(rows) == expected
        assert notes["currency"] == "AUD" and notes["income_year"] == "2025–26"
        assert rows[-1]["taxable_income"] == "$190,001 and over"
        if cat == "working-holiday":
            assert "either:\n- a foreign resident\n- Australian resident" in notes["applicability"]
            assert "NDA" in notes["applicability"] and "417" in notes["applicability"]
        if cat == "resident":
            assert rows[1]["tax_on_this_income"].startswith("16c")
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture three ATO schedules, thresholds and conditions")
    result = cli.lookup(["rates", "resident", "2025-26"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == 5 and result["results"][0]["tax_on_this_income"] == "Nil"
    assert result["meta"]["income_year"] == "2025–26"
    print("[PASS] live resident table and tax-free band")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
