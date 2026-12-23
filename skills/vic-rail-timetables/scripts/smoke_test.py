#!/usr/bin/env python3
"""Exercise the schedule join offline and fetch one live stop sample."""
import argparse
import csv
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/metro.json"
TODAY = date(2026, 12, 23)


def archive(sample):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as feed:
        for name, rows in sample.items():
            text = io.StringIO()
            writer = csv.DictWriter(text, fieldnames=rows[0].keys() if rows else ["service_id", "date", "exception_type"])
            writer.writeheader()
            writer.writerows(rows)
            feed.writestr(name + ".txt", text.getvalue())
    return raw.getvalue()


def fixtures():
    for mode, stop, first in [("metro", "10117", "05:04:00"), ("vline", "20314", "04:47:00"),
                              ("tram", "10311", "05:36:00")]:
        args = argparse.Namespace(command="departures", mode=mode, stop_id=stop, date=None)
        sample = json.loads(SAMPLE.with_name(mode + ".json").read_text())
        data = cli.read_feed(archive(sample), args, TODAY, {})
        assert data["meta"]["total"] == 2 and data["results"][0]["departure_time"] == first
        print("[PASS] fixture scheduled pickups", mode)


if __name__ == "__main__":
    fixtures()
    result = cli.run(["stops", "--mode", "metro", "Jordanville", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["latest_data"] and result["results"][0]["stop_id"]
    print("[PASS] live stop search", result["meta"]["latest_data"])
