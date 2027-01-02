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
    (("at", "--lat", "-37.631", "--lon", "176.183"), lambda data: [row["inside"] for row in data["results"]] == [True, True, True]),
    (("at", "--lat", "-37.637", "--lon", "176.183", "--within", "100"), lambda data: [row["inside"] for row in data["results"]] == [False, False, True]),
    (("at", "--lat", "-41.29", "--lon", "174.78"), lambda data: all(row["inside"] is None for row in data["results"])),
]

if __name__ == "__main__":
    raise SystemExit(main())
