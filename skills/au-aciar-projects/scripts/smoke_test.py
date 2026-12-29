#!/usr/bin/env python3
"""Check a synthetic record and one live ACIAR project."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/project.html").read_text(encoding="utf-8")


def invoke(*args, page=PAGE, code=0, today=date(2026, 12, 23)):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        data = cli.lookup(list(args) + ["--json"], today)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def fixtures():
    data = invoke("test-2024-006")
    m = data["meta"]
    assert m["returned"] == m["total"] == 1 and m["latest_data"] == "2026-03-19" and m["paging_complete"]
    row, = data["results"]
    assert row["code"] == "TEST/2024/006" and row["title"] == "Sample & Example"
    assert row["locations"] == ["Country A", "Country B"] and row["program"] == "Example"
    assert row["start_month"] == "2026-01" and row["end_month"] == "2027-03"
    assert row["budget_aud"] == 123456 and row["commissioned_organisation"] == "Sample University"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: project identity, budget, months, locations and organisation")
    data = cli.lookup(["LS/2019/118"])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        assert data["results"], data
        row, = data["results"]
        print("[PASS] live", row["code"], row["budget_aud"], "AUD", row["end_month"], row["warnings"])
