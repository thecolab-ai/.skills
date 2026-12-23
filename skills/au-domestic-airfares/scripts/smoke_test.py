#!/usr/bin/env python3
"""Check real publication markup and a live monthly download."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    _, released, end = cli.release(data["html"], date(2026, 12, 23))
    assert (released, end) == ("2026-12-21", "2026-12")
    rows = cli.parse(data["csv"], "2010-02", "2010-02")
    assert len(rows) == 2 and rows[0]["return_fare_aud"] == "264.5"
    return data


def main():
    fixture()
    print("[PASS] fixture release and reporting month")
    run = subprocess.run([sys.executable, cli.__file__, "--month", "2026-12", "--city", "Darwin", "--json"],
                         timeout=55, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) > 0 and data["meta"]["latest_data"] >= "2026-12"
    print("[PASS] live Darwin return fares", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
