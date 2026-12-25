#!/usr/bin/env python3
"""Check an offline sample and the live ticket lists."""
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    groups, rules = cli.parse(page)
    assert groups["One Way"]["Example 1"]["price"] == "2.50"
    assert rules["incorrect_ticket_charges"] == {"Trailer": "3", "Truck": "5"}
    return page


def main():
    fixture()
    print("[PASS] fixture vehicle prices")
    run = subprocess.run([sys.executable, cli.__file__, "return", "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) == 7 and data["meta"]["total"] == 14
    print("[PASS] live Mantaray return fares", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
