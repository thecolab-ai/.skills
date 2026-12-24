#!/usr/bin/env python3
"""Read a two-page locator fixture and check the public feed."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture(*args, samples=SAMPLES, now=NOW):
    with patch.object(cli, "read", side_effect=samples):
        return cli.lookup(args, now)


def check():
    data = fixture("--postcode", "0800")
    assert [r["record_id"] for r in data["results"]] == [1658, 1936]
    assert data["meta"]["listed"] == 4 and data["meta"]["paging_complete"]
    row, = fixture("--locality", "Richmond", "--state", "vic")["results"]
    assert row["address"] == "SP041 Victoria Gardens SC, 620 Victoria Street" and row["postcode"] == "3121"


if __name__ == "__main__":
    check()
    print("[PASS] fixture locality, second address line and postcode")
    data = cli.lookup(["--postcode", "2000"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    else:
        assert data["meta"]["paging_complete"] and data["results"]
        assert all(r["postcode"] == "2000" and r["address"] for r in data["results"])
        print("[PASS] live THN directory listings", data["meta"]["listed"])
