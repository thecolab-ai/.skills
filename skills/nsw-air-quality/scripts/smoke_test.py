#!/usr/bin/env python3
"""Check a trimmed station feed before making one live request."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-24T00:15:00+10:00")


def fixture(*args, rows=SAMPLE, final=cli.URL):
    source = (json.dumps(rows).encode(), "application/json", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=source):
        return cli.lookup(args, NOW)


def check():
    reply = fixture()
    assert reply["meta"]["stations"] == 3 and reply["meta"]["source_records"] == 6
    assert reply["meta"]["partial"] and reply["meta"]["incomplete_stations"] == ["Parramatta North"]
    randwick, liverpool, parramatta = reply["results"]
    assert randwick["category"] == "GOOD" and randwick["value"] == 5.243
    assert liverpool["value"] == -2.609 and liverpool["unit"] == "µg/m³"
    assert parramatta["category"] is None and parramatta["value"] is None
    assert reply["meta"]["latest_data"] == "2026-12-23T23:00:00+10:00"


if __name__ == "__main__":
    check()
    print("[PASS] fixture station categories, missing observations and units")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
        else:
            print("[FAIL]", error["message"])
            raise SystemExit(error["code"])
    else:
        assert data["meta"]["stations"] == len(data["results"]) > 0
        assert any(not row["incomplete"] for row in data["results"])
        print("[PASS] live map", data["meta"]["stations"], "stations", data["meta"]["latest_data"])
