#!/usr/bin/env python3
"""Check a trimmed sample and one live register query."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
INFO = {"dataset_id": "building-permits", "metas": {"default": {"data_processed": "2026-12-22T16:04:45+00:00"}}}
ARGS = ["--council-ref", "BP-2019-1041"]


def fixture(page=SAMPLE, args=ARGS, now=datetime(2026, 12, 23, tzinfo=timezone.utc)):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[INFO, page]):
        return cli.read(args, now)


def check_fixture():
    data = fixture()
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 4
    first = data["results"][0]
    assert first["estimated_cost_of_works"] == 100000
    assert first["permit_certificate_type"] == "Certificate of Final Inspection"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture loading dock certificates")
    data = cli.read(["--address", "Queen Victoria Market", "--limit", "3"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        assert data["meta"]["partial"] and len(data["results"]) == 3
        print("[PASS] live market entries", data["meta"]["total"])
