#!/usr/bin/env python3
"""Check zone labels and one live public map point."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
POINT = ["--point", "151.66", "-32.90"]


def fixture():
    rows, issues = cli.schedules(SAMPLE["features"])
    assert not issues and len(rows) == 2
    assert rows[0]["collection"] == "Tuesday Week 1"
    assert rows[1]["week"] == 2 and rows[1]["calendar_url"].endswith("fri.png")


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture calendar labels and separate zone matches")
    doc = cli.lookup(POINT)
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    else:
        assert doc["results"], doc.get("error")
        assert any(row["calendar_url"] for row in doc["results"])
        print("[PASS] live", doc["results"][0]["collection"], doc["meta"]["latest_data"], doc["meta"]["issues"])
