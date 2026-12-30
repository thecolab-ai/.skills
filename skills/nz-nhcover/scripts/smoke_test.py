#!/usr/bin/env python3
"""Check offline scope and live NHCover."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture topics and limits")
    out = cli.run(["home"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] NHCover: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert out["meta"]["topics"] == 7 and "GST" in " ".join(out["results"][0]["lines"])
    print("[PASS] live NHCover")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
