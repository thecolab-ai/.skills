#!/usr/bin/env python3
"""Check offline scope and live sections."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture chapters and sections")
    out = cli.run(["6.5"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] sections: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["heading"] and r["paragraphs"] for r in out["results"])
    print("[PASS] live MBIE exemption guide sections")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
