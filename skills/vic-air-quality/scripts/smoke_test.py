#!/usr/bin/env python3
"""Check Victoria air readings and forecasts against fixtures and live feeds."""
from datetime import datetime
import json
from pathlib import Path
import time
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T14:00:00+00:00")


def fixture(*args, samples=SAMPLES):
    with patch.object(cli.nzfetch, "fetch_json", return_value=samples.get(args[0])):
        return cli.lookup(args, NOW)


def check():
    reply = fixture("sites", "--site", "mildura")
    assert reply["meta"]["returned"] == 2 and not reply["meta"]["partial"]
    sensor, standard = reply["results"]
    assert sensor["id"] != standard["id"] and sensor["site_type"] == "Sensor"
    assert sensor["measurements"][0]["parameter"] == "Particles"
    assert standard["measurements"][1]["average"] == 1.7
    assert standard["measurements"][1]["hours"] == 24
    assert standard["measurements"][1]["unit"] == "µg/m³"
    all_sites = fixture("sites")
    assert all_sites["meta"]["partial"] and all_sites["meta"]["total"] == 3
    hourly, rolling = all_sites["results"][2]["measurements"]
    assert hourly["average"] is None and rolling["average"] == 5
    forecast = fixture("forecasts", "--region", "melB")
    assert forecast["results"][0]["forecast"] == "Good"
    assert forecast["meta"]["latest_data"] == "2026-12-23T06:00:00Z"


if __name__ == "__main__":
    check()
    print("[PASS] fixture hourly, rolling, missing and forecast records")
    for command in ("sites", "forecasts"):
        reply = cli.lookup([command])
        if "error" in reply:
            error = reply["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", command, error["message"])
                if error["code"] == 4 or error.get("retry_after"):
                    break
            else:
                print("[FAIL]", command, error["message"], reply["meta"].get("skipped", [])[:2])
                raise SystemExit(error["code"])
        else:
            assert reply["meta"]["returned"] == len(reply["results"]) > 0
            if command == "sites":
                assert any(m["average"] is not None for r in reply["results"] for m in r["measurements"])
            else:
                assert any(r["forecast"] != "No data" for r in reply["results"])
            print("[PASS] live", command, len(reply["results"]), reply["meta"]["latest_data"])
        if command == "sites":
            time.sleep(2)
