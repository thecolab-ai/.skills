#!/usr/bin/env python3
"""Check an incomplete schedule, then one live directory lookup."""
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    doc = (Path(__file__).resolve().parents[1] / "tests/fixtures/stores.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc):
        data = cli.lookup(["find", "example", "--json"])
    assert data["meta"]["paging_complete"]
    assert data["meta"]["data_date"] is None
    assert data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["source_url"] == cli.URL
    assert len(data["results"]) == 1
    row = data["results"][0]
    assert row["time_zone"] == "Australia/Adelaide" and row["phone"] is None
    assert row["hours"]["Monday"] == "7:00am - 9:00pm"
    assert row["hours"]["Sunday"] is None and row["hours"]["Public Holiday"] is None
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: missing days, local time, phone and provenance")
    data = cli.lookup(["find", "Norwood"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert data["meta"]["directory_total"] >= len(data["results"]) > 0
    assert any(row["name"] == "Norwood" and row["hours"]["Monday"] for row in data["results"])
    print("[PASS] live: Norwood hours from", data["meta"]["directory_total"], "stores")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
