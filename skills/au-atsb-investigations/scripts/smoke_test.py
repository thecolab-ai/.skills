#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from pathlib import Path

import cli



def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    rows, last, skipped = cli.parse(page, 677)
    assert not skipped and len(rows) == 2 and last == 677
    assert rows[0]["number"] == "MO-2026-003" and rows[1]["listed_date"] == "2026-10-15"
    return page


def main():
    fixture()
    print("[PASS] fixture register cards and last page")
    p = subprocess.run([sys.executable, cli.__file__, "--json"],
                       timeout=25, text=True, capture_output=True)
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert data["meta"]["page"] == 1 and data["meta"]["next_page"] == 2
    print("[PASS] live ATSB investigations", len(data["results"]), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
