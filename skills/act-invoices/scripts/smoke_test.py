#!/usr/bin/env python3
"""Check one filtered public invoice page."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run(["--abn", "64086174781", "--limit", "2", "--json"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and all(r["supplier_abn"].replace(" ", "") == "64086174781" for r in rows)
    print("[PASS] live payments", len(rows), "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
