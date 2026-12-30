#!/usr/bin/env python3
"""Check offline scope and live rebate."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture rating year and amounts")
    out = cli.run([])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] rebate: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["maximum_rebate_nzd"] and r["due_to_council"] and len(r["form_links"]) == 3 for r in out["results"])
    print("[PASS] live Govt.nz rates rebate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
