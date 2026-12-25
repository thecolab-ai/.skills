#!/usr/bin/env python3
"""Check a trimmed response and live sensor readings."""
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, 11, 42, tzinfo=timezone.utc)


def fixture(*args, sample=SAMPLE, now=NOW):
    pages = deepcopy([sample["sensors"], sample["latest"]])
    with patch.object(cli.nzfetch, "fetch_json", side_effect=pages):
        return cli.read(args, now)


def check_fixture():
    data = fixture("--location", "royal")
    row, = data["results"]
    assert row["device_id"] == "aws5-0999" and row["airtemperature"] == 12.1
    assert row["local_time"] == "2026-12-23T22:33:49+11:00" and not row["stale"]
    assert set(row["missing"]) == {"pm10", "pm25", "noise"} and row["pm10"] is None
    assert data["meta"]["units"]["pm25"] == "µg/m³"
    tied = deepcopy(SAMPLE)
    latest = tied["latest"]
    first = latest["results"][0]
    latest["results"].append(dict(first, airtemperature=first["airtemperature"] + 1))
    latest["total_count"] += 1
    data = fixture("--device", first["device_id"], sample=tied)
    assert data["meta"]["total_devices"] == SAMPLE["sensors"]["total_count"]
    assert data["meta"]["tied_latest_devices"] == [first["device_id"]]
    assert {r["airtemperature"] for r in data["results"]} == {first["airtemperature"], first["airtemperature"] + 1}
    latest["results"][-1] = dict(first)
    assert fixture(sample=tied)["error"]["code"] == 6


if __name__ == "__main__":
    check_fixture()
    data = cli.read([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        assert data["meta"]["returned"] == len(data["results"])
        assert data["meta"]["total_devices"] == len({row["device_id"] for row in data["results"]}) > 0
        print("[PASS] live devices, stale, latest UTC", *(data["meta"][k] for k in
                                                        ("returned", "stale_devices", "latest_data")))
