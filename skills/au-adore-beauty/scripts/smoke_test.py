#!/usr/bin/env python3
"""Check listing fixtures and one live clearance page."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")
URL = cli.BASE + cli.PATHS["offers"]


def fixture():
    rows, total, skipped = cli.parse(PAGE, URL, 1)
    assert total == len(rows) == 2 and not skipped
    assert rows[0]["title"] == "Sample Pencil"
    assert rows[0]["display_price"] == "$39 - $52" and rows[0]["crossed_out"] == "$65.00"
    assert rows[1]["manufacturer_rrp"] == "$62.5" and "crossed_out" not in rows[1]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture range and comparison labels")
    result = cli.run(["clearance"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    assert 0 < len(result["results"]) == result["meta"]["on_page"] - result["meta"]["skipped_count"]
    assert all(r["display_price"] for r in result["results"])
    print("[PASS] live clearance cards")
