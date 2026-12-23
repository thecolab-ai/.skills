#!/usr/bin/env python3
"""Check trimmed RBA files before two bounded live requests."""
from datetime import date
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
TODAY = date(2026, 12, 23)


def check_fixtures():
    cash = (FIXTURES / "f1.csv").read_text(encoding="utf-8")
    fx = (FIXTURES / "f11.1.csv").read_text(encoding="utf-8")
    row, meta = cli.parse_table(cash, None, None, TODAY)
    assert row["cash_rate_target"] == row["interbank_overnight_cash_rate"] == "4.85"
    assert row["date"] == meta["latest_data"] == "2026-12-22"
    assert meta["publication_date"] == "2026-12-23" and "note" in meta
    row, meta = cli.parse_table(fx, "NZD", date(2026, 12, 21), TODAY)
    assert row["indicative_rate"] == "1.2087" and row["units"] == "NZD per AUD"
    assert meta["latest_data"] == "2026-12-23"
    return cash, fx


def main():
    check_fixtures()
    print("[PASS] fixture F1 and F11.1 dates, units and values")
    for args, field in [(["cash"], "cash_rate_target"), (["fx", "NZD"], "indicative_rate")]:
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", args[0], error["message"])
                break
            print("[FAIL]", args[0], error["message"])
            return 1
        row, = result["results"]
        assert row["date"] == result["meta"]["latest_data"] and row[field]
        print("[PASS] live", field, row["date"], row[field])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
