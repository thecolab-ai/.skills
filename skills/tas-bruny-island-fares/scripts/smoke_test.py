#!/usr/bin/env python3
"""Verify three visitor fare tables then one live request."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    today = date(2026, 12, 23)
    fares = [cli.parse(page, k, today) for k in cli.TABLES]
    assert [len(table) for table in fares] == [12, 2, 6]
    assert set(fares[0][0]["return_fares"].values()) == {"Free"}
    assert fares[2][-1]["return_fares"]["Saver return fares"] == "$12.34"
    return page


def main():
    fixture()
    print("[PASS] fixture visitor, concession and wide vehicle fares")
    run = subprocess.run([sys.executable, cli.__file__, "visitor", "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) == 12
    assert all(len(r["return_fares"]) == 3 for r in data["results"])
    print("[PASS] live visitor fares", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
