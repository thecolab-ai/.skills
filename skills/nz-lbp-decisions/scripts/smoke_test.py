#!/usr/bin/env python3
"""Check offline complaint parsing and one published anonymised decision."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture decisions and omitted fields")
    out = cli.run(["CB26816"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] case: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["complaint"] == "CB26816" and r["decision_date"] and r["grounds"] for r in out["results"])
    print("[PASS] live Board decision labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
