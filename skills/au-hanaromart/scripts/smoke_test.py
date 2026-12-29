#!/usr/bin/env python3
"""Check a trimmed directory and fetch the store page once."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    page = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
    with patch.object(cli, "fetch", return_value=page):
        data = cli.request(["4870", "--json"])
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    row, = data["results"]
    assert row["store"] == "CAIRNS" and row["postcode"] == "4870"
    assert row["timezone"] == "Australia/Brisbane" and not row["warnings"]
    assert "Sun 9am - 6pm" in row["trading_hours"]
    return page


def main():
    check_fixture()
    print("[PASS] fixture: postcode and local trading hours")
    data = cli.request(["--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    meta = data["meta"]
    assert meta["total"] == len(data["results"]) > 0
    assert all(r["store"] and r["trading_hours"] for r in data["results"])
    print("[PASS] live", meta["total"], "store cards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
