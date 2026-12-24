#!/usr/bin/env python3
"""Check offline scope and live residence."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture topics and limits")
    out = cli.run(["carlaw-park-student-village"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] residence: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert len(out["results"][0]["weekly_rates_nzd"]) == 3 and out["meta"]["room_notes"]
    print("[PASS] live residence")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
