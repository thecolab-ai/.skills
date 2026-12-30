#!/usr/bin/env python3
"""One route and its operating days."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture runs, warnings and notices")
    result = cli.run(["bream-bay", "--json"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    runs = result["results"]
    if len(runs) < 2 or not all(r["operating_days"] and r["stops"][0]["role"] == "Depart" for r in runs):
        print("[FAIL] live Bream Bay departures")
        return 1
    print("[PASS] live Bream Bay departures", len(runs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
