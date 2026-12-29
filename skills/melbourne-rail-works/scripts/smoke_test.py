#!/usr/bin/env python3
"""Check split passenger panels and multi-notice table cells."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
LILY = (ROOT / "Lilydale.html").read_text()
CRAN = (ROOT / "Cranbourne.html").read_text()
TODAY = date(2026, 12, 23)


def fixtures():
    rows = cli.parse(LILY, "Lilydale", TODAY)[0]
    assert len(rows) == 6 and rows[5]["period"] == "25 January to 31 January"
    cell = rows[2]["changes"][1]
    assert cell["table_days"] == cli.DAYS[2:] and len(cell["links"]) == 4
    assert "Richmond and Glen Waverley" in cell["text"] and " | " in cell["text"]
    split = cli.parse(CRAN, "Sunbury", TODAY)[0]
    assert len(split) == 6 and split[1]["passengers"] == "Sunbury passengers"
    print("[PASS] split passenger panels, grouped dates and five-week forecast")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["Frankston"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == len(result["results"]) >= 5
    print("[PASS] live Frankston tables", result["meta"]["total"])
