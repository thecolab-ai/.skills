#!/usr/bin/env python3
"""Check both directory fixtures and each live page once."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] station fixtures")
    for station in cli.STATIONS:
        data = cli.lookup([station, "--place", "Whangarei"])
        if "error" in data:
            error = data["error"]
            if error["code"] in (4, 5):
                print("[SKIP] live", error["message"])
                return 0
            print("[FAIL] live", error)
            return 1
        assert data["meta"]["total"] >= 40 and all(r["region"] == "Northland" for r in data["results"])
        print("[PASS] live", station, data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
