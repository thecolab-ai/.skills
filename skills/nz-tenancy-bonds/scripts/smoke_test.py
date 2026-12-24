#!/usr/bin/env python3
"""Read one guidance page and the general disclaimer."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture guidance, disclaimer, dates and errors")
    out = cli.run(["lodging"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] lodging: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["general_disclaimer"]["meta"]["latest_data"]
    assert any("working days" in row["text"].lower() for row in out["results"])
    print("[PASS] live lodging guidance with timeframes and dated general disclaimer")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
