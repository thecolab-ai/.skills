#!/usr/bin/env python3
"""Check both directory shapes offline and the perinatal register live."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture(*args, samples=None, now=NOW):
    with patch.object(cli, "read", side_effect=samples or SAMPLES.get(args[0], [])):
        return cli.lookup(args, now)


def check():
    data = fixture("perinatal", "--state", "NSW")
    assert [r["published_status"] for r in data["results"]] == ["Under establishment", "Operational"]
    assert data["meta"]["listed"] == 3 and data["meta"]["latest_data"] == "2026-11"
    row, = fixture("perinatal", "--find", "casey")["results"]
    assert row["address"] == "TBC" and row["published_status"] == "Due to be established in 2026-27"
    data = fixture("pelvic", "--state", "nt", "--find", "0810")
    assert "stale" in data["meta"]["warning"] and data["results"][0]["locality"] == "Coconut Grove"


if __name__ == "__main__":
    check()
    print("[PASS] fixture status, TBC and suburb")
    data = cli.lookup(["perinatal"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    else:
        assert data["meta"]["paging_complete"] and data["results"]
        assert all(r["published_status"] and r["address"] for r in data["results"])
        print("[PASS] live perinatal directory listings", data["meta"]["listed"])
