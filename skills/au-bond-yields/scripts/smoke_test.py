#!/usr/bin/env python3
"""Check daily and monthly government yields."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures"
    files = [(path / f"{k}.csv").read_text(encoding="utf-8") for k in ("daily", "monthly")]
    for text, kind, expected in zip(files, ("daily", "monthly"), ("2.541", "2.738"), strict=True):
        rows, notes = cli.parse_table(text, kind, None, date(2026, 12, 23))
        assert notes["available"] == 5 and rows[-1]["indexed"] and not rows[3]["indexed"]
        assert rows[-1]["yield_percent_pa"] == expected
    return files


def main():
    check_fixtures()
    print("[PASS] fixture nominal and indexed 10-year columns")
    for kind in cli.TABLES:
        result = cli.lookup([kind])
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                continue
            print("[FAIL]", error["message"])
            return 1
        assert len(result["results"]) == 5 and result["meta"]["available"] > 0
        print("[PASS] live RBA", kind, result["meta"]["latest_data"], result["meta"]["available"], "yields")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
