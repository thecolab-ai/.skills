#!/usr/bin/env python3
"""Check unlisted prices and date handling."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text(encoding="utf-8")
SHORT = {"iphone-screen": ("iphone-screen", 2, ["iPhone model", "TFT LCD", "OLED"])}


def check_fixture():
    with patch.dict(cli.TABLES, SHORT):
        month, (one, two), note = cli.parse(PAGE, "iphone-screen", date(2026, 12, 24))
    assert month == "2026-11" and "Third-party" in note
    assert one["prices"] == {"TFT LCD": "$123", "OLED": None}
    assert two["model"] == "Phone Two / Plus" and two["prices"]["OLED"] == "$190"


def main():
    check_fixture()
    print("[PASS] fixture screen units and missing options")
    for args in (["iphone-battery", "13 mini"], ["other", "p30 pro"]):
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
            return 0 if skip else 1
        rows = result["results"]
        assert rows and result["meta"]["returned"] == len(rows)
        print(f"[PASS] live {args[0]} matches {len(rows)} of {result['meta']['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
