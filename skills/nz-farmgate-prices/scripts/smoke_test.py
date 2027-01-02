#!/usr/bin/env python3
"""One fixture check, then bounded live checks. An outage skips; a changed source fails."""
import sys
from pathlib import Path

import cli
import test_contract


def live(label, argv, check):
    payload = cli.run(argv)
    error = payload.get("error")
    if error:
        outage = error["code"] in (4, 5)
        print(f"[{'SKIP' if outage else 'FAIL'}] live {label}: {error['message']}")
        return outage
    try:
        check(payload)
    except AssertionError as exc:
        print(f"[FAIL] live {label}: unexpected answer {exc}")
        return False
    print(f"[PASS] live {label}: {payload['meta']['returned']} of {payload['meta']['total']}")
    return True


def newest(payload):
    assert payload["meta"]["returned"] >= 8 and all(one["price"] > 50 for one in payload["results"]), payload["meta"]


LIVE = (("newest year", [], newest),)


if __name__ == "__main__":
    test_contract.tests()
    print("[PASS] fixture parser, filters and failures")
    sys.exit(0 if all([live(*one) for one in LIVE]) else 1)
