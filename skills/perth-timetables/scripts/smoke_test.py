#!/usr/bin/env python3
"""Exercise the schedule join offline and fetch one live jetty timetable."""
import argparse
import csv
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/jetty.json"
TODAY = date(2026, 12, 23)


def archive(sample):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as feed:
        for name, rows in sample.items():
            text = io.StringIO()
            writer = csv.DictWriter(text, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
            feed.writestr(name + ".txt", text.getvalue())
    return raw.getvalue()


def fixtures():
    args = argparse.Namespace(command="departures", stop_id="99997", date=None)
    data = cli.read_feed(archive(json.loads(SAMPLE.read_text())), args, TODAY, {})
    assert data["meta"]["total"] == 2 and data["results"][0]["departure_time"] == "06:30:00"
    print("[PASS] fixture scheduled ferry pickups")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["departures", "99997", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["latest_data"] and result["results"][0]["trip_id"]
    print("[PASS] live scheduled departures", result["meta"]["latest_data"])
