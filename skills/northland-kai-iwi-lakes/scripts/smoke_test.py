#!/usr/bin/env python3
"""Read both campground pages."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture camping rates and notices")
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    if len(rows) != data["meta"]["total"] or not any(r["options"] for r in rows):
        print("[FAIL] live campground rates missing")
        return 1
    print("[PASS] live campgrounds", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
