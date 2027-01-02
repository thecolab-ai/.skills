#!/usr/bin/env python3
"""Offline checks first, then one bounded live lookup."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import arcgis
import cli
import test_contract


def live(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    return code, json.loads(out.getvalue())


def main() -> int:
    with patch.object(arcgis, "now", return_value=test_contract.NOW):
        test_contract.check()
    print("[PASS] fixture parser checks")
    for args, expected in CHECKS:
        code, data = live(*args)
        if code in (4, 5):
            print("[SKIP] live", " ".join(args), data["error"]["message"])
        elif code or not expected(data):
            print("[FAIL] live", " ".join(args), data.get("error") or data["meta"])
            return 1
        else:
            print("[PASS] live", " ".join(args), "|", data["meta"]["returned"], "records, data", data["meta"]["latest_data"])
    return 0


# Command, and what a sound answer to it holds.
CHECKS = [
    (("find", "Thai Classic"), lambda data: data["results"][0]["latest"]["result"] and data["results"][0]["latest"]["completed_date"] >= "2026-12-23"),
    (("find", "pizza", "--registration", "active", "--limit", "5"), lambda data: len(data["results"]) == 5 and data["meta"]["more_available"]),
    (("history", "272.1900.00001420.001"), lambda data: len(data["results"]) >= 12),
    (("find", "Hogwarts"), lambda data: data["results"] == []),
]

if __name__ == "__main__":
    raise SystemExit(main())
