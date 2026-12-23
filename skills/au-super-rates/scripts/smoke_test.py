#!/usr/bin/env python3
"""Check both ATO super pages and a small set of annual lookups."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = {kind: (fixtures / f"{kind}.html").read_text(encoding="utf-8") for kind in cli.PAGES}
    today = date(2026, 12, 23)
    old, _ = cli.parse_page(pages["guarantee"], "guarantee", "2025–26", today)
    assert old[0]["maximum_contribution_base_aud"] == "$62,500" and old[0]["base_period"] == "quarter"
    assert old[0]["maximum_sg_payment_aud_per_quarter"] == "$7,500.00"
    new, _ = cli.parse_page(pages["guarantee"], "guarantee", "2026–27", today)
    assert new[0]["general_percent"] == "12.00" and new[0]["norfolk_island_percent"] == "11"
    assert new[0]["maximum_contribution_base_aud"] == "$270,830" and new[0]["base_period"] == "year"
    caps, _ = cli.parse_page(pages["caps"], "caps", "2026–27", today)
    assert caps[0]["general_concessional_cap_aud"] == "$32,500"
    assert caps[0]["general_non_concessional_cap_aud"] == "$130,000" and "nil" in caps[0]["balance_condition"]
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture quarterly and annual bases and general caps")
    for args in [["guarantee", "2026-27"], ["caps", "2026-27"]]:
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
