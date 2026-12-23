#!/usr/bin/env python3
"""Verify example and published council ramp listings."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture ramp identities, limits, warnings, errors")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) == 7
    assert len(data["meta"]["pilot_bay_and_mauao_notices"]) == 4
    print("[PASS] live seven council ramps and Pilot Bay notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
