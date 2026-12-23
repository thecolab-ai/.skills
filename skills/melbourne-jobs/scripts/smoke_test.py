#!/usr/bin/env python3
"""Verify published CLUE job counts and withheld cells."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def fixture(*args, rows=None, count=None):
    rows = SAMPLE["areas"] if rows is None else rows
    info = dict(total_count=len(rows) if count is None else count, results=rows[:1])
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[info, rows]):
        return cli.lookup(list(args))


def check_fixture():
    data = fixture("areas", "2025", "--area", "carlton")
    assert data["meta"]["partial"] and data["meta"]["unknown_job_counts"] == 1
    assert [r["total_jobs"] for r in data["results"]] == [0, 1773, 1571, 20, 67, None]
    data = fixture("city", "2025", "--size", "medium", rows=SAMPLE["city"])
    assert "in-municipality" in data["meta"]["source_url"]
    assert data["results"][0]["total_jobs"] == 726 and not data["meta"]["partial"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: zeros, suppression, city table and areas")
    data = cli.lookup(["areas", "2025"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert len(data["results"]) == data["meta"]["annual_rows"] > 0
    print("[PASS] live 2025 area groups", len(data["results"]), "unknown", data["meta"]["unknown_job_counts"])
