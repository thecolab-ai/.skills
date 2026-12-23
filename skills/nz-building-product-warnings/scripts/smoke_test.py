#!/usr/bin/env python3
"""Check offline scope and live notices."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture notices and scope")
    out = cli.run([])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] notices: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["scope"] and r["reference"] and r["effective_from"] for r in out["results"])
    print("[PASS] live MBIE building product notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
