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
    (("flights", "--lat", "-41.2865", "--lon", "174.7762"), lambda data: len(data["results"]) >= 20 and data["results"][0]["date_taken"] == "1938-01-31"),
    (("frames", "--lat", "-41.2865", "--lon", "174.7762", "--decade", "1950s", "--limit", "5"), lambda data: len(data["results"]) == 5 and all(row["decade"] == "1950s" for row in data["results"])),
    (("frame", "CROWN_70_E_7"), lambda data: data["results"][0]["survey"] == "70" and data["results"][0]["thumbnail_url"]),
    (("frames", "--lat", "-34", "--lon", "170"), lambda data: data["results"] == [] and data["meta"]["warnings"]),
]

if __name__ == "__main__":
    raise SystemExit(main())
