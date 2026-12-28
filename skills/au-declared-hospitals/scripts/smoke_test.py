#!/usr/bin/env python3
"""Check both directory shapes offline and the public map live."""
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
    data = fixture("private", "--postcode", "0810", "--state", "nt")
    assert [r["hospital_type"] for r in data["results"]] == ["PRIVATE OVERNIGHT", "PRIVATE SAME DAY"]
    assert data["meta"]["listed"] == 3 and data["meta"]["latest_data"] == "2026-12"
    public = fixture("public", "--find", "northern beaches")
    private = fixture("private", "--find", "frenchs forest")
    assert public["results"][0]["name"] == private["results"][0]["name"] == "NORTHERN BEACHES HOSPITAL"
    assert public["results"][0]["hospital_type"] == "PUBLIC HOSPITAL"
    assert private["results"][0]["hospital_type"] == "PRIVATE OVERNIGHT"
    assert "stale" in public["meta"]["warning"] and public["meta"]["latest_data"] == "2026-09"


if __name__ == "__main__":
    check()
    print("[PASS] fixture leading zero, dual listing and publication months")
    data = cli.lookup(["public"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    else:
        assert data["meta"]["paging_complete"] and data["results"]
        assert all(r["hospital_type"] and r["street"] for r in data["results"])
        print("[PASS] live declared public hospital listings", data["meta"]["listed"])
