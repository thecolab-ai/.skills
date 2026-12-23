#!/usr/bin/env python3
"""Check reduced international fee rows and the live table."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/table.html").read_text(encoding="utf-8")


def fixtures():
    rows, meta = cli.parse(PAGE)
    assert len(rows) == meta["total"] == 5 and not meta["partial"]
    assert meta["latest_data"] is None and meta["fee_year"] is None
    assert "approval" in meta["source_notes"] and "online only" in meta["source_notes"]
    assert rows[0]["location"] == "Wānaka, Online" and rows[0]["ielts_overall"] == "5.5"
    assert rows[1]["intake"] == "February, July*" and rows[1]["tuition_nzd_per_year"] == "$21,000"
    assert rows[2]["ielts_overall"] is None and rows[2]["tuition_nzd_per_year"] == "$999"
    assert rows[3]["scholarship_applied"] is None and rows[3]["intake"] == "February 2028"
    assert rows[4]["study_area"] == "Trades & Pre-trades"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["total"] > 0 and not data["meta"]["partial"]
    print("[PASS] live tuition listings", data["meta"]["total"])
