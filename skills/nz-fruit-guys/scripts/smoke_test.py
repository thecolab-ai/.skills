#!/usr/bin/env python3
"""Read one fruit box."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture fruit box GST labels and holiday notices")
    data = cli.run(["home", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    if len(rows) != data["meta"]["total"] or not any(r["price"] for r in rows):
        print("[FAIL] live fruit box or prices missing")
        return 1
    print("[PASS] live home sizes", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
