#!/usr/bin/env python3
"""Check EECA workbook parsing and live underfloor products."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture workbook and saved flags")
    out = cli.run(["underfloor"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] products: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["zone_flags"] and r["r_value"] > 0 for r in out["results"])
    print("[PASS] live EECA list with R-values and climate zone flags")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
