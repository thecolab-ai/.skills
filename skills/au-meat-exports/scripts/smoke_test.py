#!/usr/bin/env python3
"""Check DAFF fixture and live red meat export summary."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "december.html"
TODAY = date(2026, 12, 23)


def check_fixture():
    day, rows = cli.parse(SAMPLE.read_text(encoding="utf-8"), TODAY)
    assert day == date(2026, 12, 22)
    assert rows["Japan"]["beef"] == 12732830 and rows["Japan"]["chilled"] == 5054376
    assert rows["USA West Coast"]["buffalo"] == 17956
    assert rows["Total Aus"]["total"] == 149990733


def main():
    check_fixture()
    print("[PASS] fixture: product columns, date and national total")
    try:
        data = cli.lookup(product="lamb")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert {row["area"] for row in data["results"]} == cli.AREAS
    assert all(list(row["kg"]) == ["lamb"] for row in data["results"])
    print(f"[PASS] live: {len(data['results'])} rows updated {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
