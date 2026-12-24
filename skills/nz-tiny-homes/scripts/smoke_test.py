#!/usr/bin/env python3
"""Check offline scope and live Modspace."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture prices and exclusions")
    out = cli.run([])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] Modspace: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["home_nzd_incl_gst"] > 0 and r["floor_area_sqm"] for r in out["results"])
    print("[PASS] live Modspace")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
