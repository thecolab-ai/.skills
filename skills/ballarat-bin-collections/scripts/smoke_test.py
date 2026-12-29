#!/usr/bin/env python3
"""Exercise the schedule sample and one street."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
INFO = {"dataset_id": "waste-collection-days", "metas": {"default": {"data_processed": "2026-12-22T15:02:36+00:00"}}}
ARGS = ["--street", "Example Road", "--suburb", "Example"]
NOW = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)


def fixture(*args, pages=None, now=NOW):
    with patch.object(cli, "get", side_effect=[INFO] + ([SAMPLE] if pages is None else pages)):
        return cli.read(ARGS + list(args), now)


def check_fixture():
    data = fixture()
    assert data["meta"]["matched_properties"] == 2 and data["meta"]["dates_missing"]
    assert fixture("--number", "1")["results"][0]["next_glass"] == "2027-01-19"
    assert fixture("--number", "2")["results"][0]["nextgreen"] is None


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture collection schedules")
    result = cli.read(["--street", "Sturt Street", "--suburb", "Ballarat Central"])
    if "error" in result:
        if result["error"]["code"] in (4, 5):
            print("[SKIP] network error", result["error"])
        else:
            raise SystemExit(result["error"])
    else:
        meta = result["meta"]
        assert sum(r["property_count"] for r in result["results"]) + meta["skipped_count"] == meta["street_records"]
        print("[PASS] live street", meta["street_records"], "records", meta["schedules"], "schedules")
