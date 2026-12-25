#!/usr/bin/env python3
"""Check real sample and compare a live export with the catalogue."""
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture(*args, rows=SAMPLE, count=len(SAMPLE), stamp="2026-12-11T01:55:16+00:00"):
    info = {"dataset_id": cli.DATASET, "metas": {"default": {"data_processed": stamp, "records_count": count}}}
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[info, deepcopy(rows)]):
        return cli.read(args, NOW)


def check_fixture():
    data = fixture("--address", "Zen", "--completed", "2012", "--area", "Melbourne CBD")
    row, = data["results"]
    assert row["resi_dwellings"] == 427 and row["town_planning_application"] is None
    assert row["office_flr"] == 42 and not data["meta"]["stale"]


if __name__ == "__main__":
    check_fixture()
    data = cli.read(["--stage", "completed", "--limit", "3"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        assert data["meta"]["total"] >= len(data["results"]) > 0
        assert all(r["year_completed"] for r in data["results"])
        print("[PASS] live export records, completed records, processing time",
              *(data["meta"][k] for k in ("source_rows", "total", "latest_data")))
