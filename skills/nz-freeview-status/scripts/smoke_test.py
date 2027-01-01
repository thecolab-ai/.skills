#!/usr/bin/env python3
"""Check the offline tab layout and one network status page."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture service labels and partial results")
    report = cli.run([])
    if "error" in report:
        error = report["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert not report["meta"]["skipped"], report["meta"]["skipped"]
    assert {row["service"] for row in report["results"]} == set(cli.SERVICES.values())
    print("[PASS] live service panels", report["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
