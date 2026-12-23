#!/usr/bin/env python3
"""Check all AOFM fixture layouts and a bounded live bond table."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = {kind: (fixtures / (title.lower().replace(" ", "-") + ".html")).read_text(encoding="utf-8")
             for kind, (title, _) in cli.KINDS.items()}
    for kind, page in pages.items():
        rows, notes = cli.parse_page(page, kind, date(2026, 12, 23))
        assert notes["total"] == len(rows) == 2 and notes["latest_data"] == "2026-12-18"
        if kind == "notes":
            assert rows[0]["coupon_percent_pa"] is None and rows[0]["term_sheet_url"] is None
            assert rows[1]["isin"] == "AU2CLT250672"
        elif kind == "indexed":
            assert rows[0]["coupon_percent_pa"] == "0.75" and rows[0]["maturity"] == "2027-11-21"
        else:
            assert rows[1]["face_value_aud_million"] == 6000
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture three AOFM weekly tables")
    result = cli.lookup(["bonds"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] > 1
    assert all(r["term_sheet_url"] for r in result["results"])
    print("[PASS] live Treasury Bonds", result["meta"]["latest_data"], result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
