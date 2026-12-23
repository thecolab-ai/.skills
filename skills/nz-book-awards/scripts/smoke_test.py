#!/usr/bin/env python3
"""Check both archive fixtures and each live page once."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] archive fixtures")
    for series in cli.SERIES:
        data = cli.lookup([series])
        if "error" in data:
            error = data["error"]
            if error["code"] in (4, 5):
                print("[SKIP] live", error["message"])
                return 0
            print("[FAIL] live", error)
            return 1
        years = data["meta"]["archive_years"]
        assert len(years) > 25 and all(r["award_year"] == max(years) for r in data["results"])
        print("[PASS] live", series, data["meta"]["archive_total"], max(years))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
