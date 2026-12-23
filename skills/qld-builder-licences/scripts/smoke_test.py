#!/usr/bin/env python3
"""Check a bounded QBCC company lookup."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run(["--number", "15008426", "--limit", "2", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert len(result["results"]) == min(result["meta"]["total"], 2) > 0
    assert all(r["licence_number"] == 15008426 and r["licence_status"] is None for r in result["results"])
    print("[PASS] live QBCC licence classes", result["meta"]["total"], result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
