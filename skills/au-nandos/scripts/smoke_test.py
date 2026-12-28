#!/usr/bin/env python3
"""Check an offline schedule then a live branch."""
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["hours", "wa/example", "--json"]


def check_fixture():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/branch.html").read_text()
    with patch.object(cli, "fetch", return_value=page):
        data = cli.request(ARGS)
        assert data["meta"]["source_url"] == cli.BASE + "wa/example"
        row, = data["results"]
        assert row["street"] == "1 Sample St" and row["postcode"] == "6000"
        assert row["hours"]["Friday"]["opens"] == "Closed"
        assert row["hours"]["Public holidays"]["closes"] == "18:00"
    return page


def main():
    check_fixture()
    print("[PASS] fixture: restaurant address, closure and holiday row")
    data = cli.request(["hours", "wa/william-st-perth"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    row, = data["results"]
    assert row["state"] == "WA" and len(row["hours"]) == 8
    print("[PASS] live", row["name"], row["hours"]["Monday"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
