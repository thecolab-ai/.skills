#!/usr/bin/env python3
"""Check notices, centre groups and one live directory."""
import json
from pathlib import Path
import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FILES / "directory.html").read_text()
DATA = (FILES / "centres.json").read_text()


def fixture():
    root = cli.HOME + "north/auckland/"
    stamp, news, links = cli.notices(PAGE, root, "labtests")
    assert links == [root + "example/"] and "holiday hours" in news and stamp.startswith("2025-01-08")
    rows, skipped, issues = cli.centres(json.loads(DATA), root)
    assert not skipped and not issues and len(rows) == 2
    assert rows[0]["opening_hours"][0] == "Closed 20 December" and rows[0]["extra_info"] == "Example restriction"
    assert rows[1]["address"] == "6 Sample Road, Example, 0124"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run(["northland"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    print("[PASS] live Northland centres", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
