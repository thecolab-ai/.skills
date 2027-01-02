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
    (("parks", "--has", "bbq", "--has", "toilet", "--has", "playground", "--board", "Hibiscus and Bays"), lambda data: "11043" in [row["site"] for row in data["results"]]),
    (("parks", "--has", "bbq", "--has", "toilet", "--lat", "-36.8485", "--lon", "174.7633", "--within", "2000"), lambda data: all(row["nearest_m"] <= 2000 for row in data["results"]) and len(data["meta"]["sources"]) == 2),
    (("park", "Mairangi Bay Beach"), lambda data: data["results"][0]["site"] == "11043" and len(data["results"][0]["items"]) >= 3),
    (("park", "Hogwarts"), lambda data: data["results"] == []),
]

if __name__ == "__main__":
    raise SystemExit(main())
