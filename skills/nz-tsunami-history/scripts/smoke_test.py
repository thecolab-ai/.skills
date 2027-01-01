#!/usr/bin/env python3
"""One archive request, without printing restricted data."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture precision, validity, missing and zero observations")
    data = cli.run(["--place", "Lyttelton", "--year", "1960", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network:", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"])
        return 1
    assert data["meta"]["latest_data"][:4] >= "2019"
    assert all("lyttelton" in r["place"].casefold() for r in data["results"])
    print("[PASS] live historical search")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
