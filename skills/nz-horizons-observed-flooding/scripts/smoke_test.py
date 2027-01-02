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
    (("at", "--lat", "-40.2246", "--lon", "175.56791"), lambda data: "2024-10-14" in [row["event_date"] for row in data["results"]]),
    (("at", "--lat", "-39.93", "--lon", "175.06", "--within", "500"), lambda data: {row["relation"] for row in data["results"]} == {"inside", "nearby"}),
    (("layers",), lambda data: len(data["results"]) >= 20 and all(row["shapes"] for row in data["results"])),
    (("at", "--lat", "-40.355", "--lon", "175.611"), lambda data: data["results"] == [] and not data["meta"]["partial"]),
]

if __name__ == "__main__":
    raise SystemExit(main())
