#!/usr/bin/env python3
"""Check both ATO work expense pages and a small set of annual lookups."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = {kind: (fixtures / f"{kind}.html").read_text(encoding="utf-8") for kind in cli.PAGES}
    today = date(2026, 12, 23)
    car, notes = cli.parse_page(pages["car"], "car", "2026-27", today)
    assert car[0]["cents"] == 91 and notes["page_limit"].startswith("5,000 ")
    home, notes = cli.parse_page(pages["home"], "home", "2020-21", today)
    assert home[0]["cents"] == 52 and notes["latest_year"] == "2025-26"
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture car and working from home rates")
    for args in [["car", "2026-27"], ["home", "2025-26"]]:
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                return 0
            print("[FAIL]", error["message"])
            return 1
        assert len(result["results"]) == result["meta"]["total"] > 0
        print("[PASS] live", result["meta"]["method"], result["results"][0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
