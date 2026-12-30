#!/usr/bin/env python3
"""Check offline scope and live listings."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture public sale listings")
    out = cli.run(["Henderson"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] listings: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["reported_total"] >= len(out["results"]) > 0
    assert all(r["reference"] and r["sale_terms"] and r["suburb"] == "Henderson" for r in out["results"])
    print("[PASS] live Barfoot residential sale listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
