#!/usr/bin/env python3
"""Check a trimmed search and a second organisation in the live register."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/sample.json"
PACKAGE, PAGE = json.loads(FILE.read_text(encoding="utf-8"))


def invoke(*args, page=PAGE, package=PACKAGE, failure=None, expected=0):
    responses = [{"success": True, "result": item} for item in (package, page)]
    with patch.object(cli.nzfetch, "fetch_json", side_effect=failure or responses):
        data = cli.lookup(list(args) + ["--json"])
    assert data.get("error", {}).get("code", 0) == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["results"] == []
    return data


def fixtures():
    data = invoke("2024-25", "Palm Island")
    assert data["meta"]["paging_complete"] and data["meta"]["latest_data"] == "2024-25"
    row, = data["results"]
    assert row[cli.AMOUNT] == 150000 and row[cli.AGREEMENT] == 309000
    print("[PASS] fixture: annual cash and agreement funding")


def main():
    with patch.object(cli.time, "sleep"):
        fixtures()
    data = cli.lookup(["2024-25", "Yarrabah Digital Service Centre", "--json"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live:", data["error"]["message"])
        return
    assert any(row["Program title"] == "Yarrabah Digital Service Centre" and row[cli.AMOUNT] == 52500
               for row in data["results"]), data.get("error")
    print("[PASS] live: Yarrabah Digital Service Centre AUD 52,500")


if __name__ == "__main__":
    main()
