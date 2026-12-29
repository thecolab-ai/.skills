#!/usr/bin/env python3
"""Check an offline schedule card and the live market listing."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    file = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(file.read_text())["page"]
    with patch.object(cli, "fetch", return_value=page):
        data = cli.request(["brunswick", "--day", "tuesday", "--json"])
    row, = data["results"]
    assert row["suburb"] == "Fitzroy" and row["hours"] == "TUESDAYS 8:30AM-12:30PM"
    assert "blue wall" in row["venue"] and "Wurundjeri" in row["country"]
    assert "December 20 to January 4" in data["meta"]["announcement"]
    return page


def main():
    check_fixture()
    print("[PASS] fixture: notice, weekday and venue")
    data = cli.request(["--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"]["message"])
        return 1
    assert data["results"] and len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
    print("[PASS] live", len(data["results"]), "markets, skipped", data["meta"]["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
