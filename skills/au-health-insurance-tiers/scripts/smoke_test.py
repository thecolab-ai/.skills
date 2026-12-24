#!/usr/bin/env python3
"""Check both ATO health insurance pages and a small set of annual lookups."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = {kind: (fixtures / f"{kind}.html").read_text(encoding="utf-8") for kind in cli.PAGES}
    today = date(2026, 12, 23)
    rows, _ = cli.parse_page(pages["surcharge"], *cli.periods("surcharge", "2026-27"), today)
    assert rows[-1]["family_aud"] == "$328,001 or more" and rows[-1]["medicare_levy_surcharge"] == "1.5%"
    for day, rate in [("2026-03-31", "24.288%"), ("2026-04-01", "24.118%")]:
        rows, notes = cli.parse_page(pages["rebate"], *cli.periods("rebate", day), today)
        assert notes["income_year"] == "2025–26" and len(rows) == 4
        assert rows[0]["rebate_by_oldest_person_covered"]["Under 65 years old"] == rate
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture surcharge thresholds and rebate periods")
    for args in [["surcharge", "2026-27"], ["rebate", "2026-07-01"]]:
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                return 0
            print("[FAIL]", error["message"])
            return 1
        assert len(result["results"]) == result["meta"]["total"] > 0
        print("[PASS] live", args[0], result["meta"]["total"], "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
