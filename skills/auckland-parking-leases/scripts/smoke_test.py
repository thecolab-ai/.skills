#!/usr/bin/env python3
"""One AT lease directory read."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture lease prices, area index and closure")
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    if len(rows) != data["meta"]["listed"] or not any(r["monthly_options"] for r in rows):
        print("[FAIL] live lease listing or prices missing")
        return 1
    print("[PASS] live lease directory", len(rows), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
