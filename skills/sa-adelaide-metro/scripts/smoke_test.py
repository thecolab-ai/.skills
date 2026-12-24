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

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
TODAY = date(2026, 12, 23)


def archive(sample):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as feed:
        for name, rows in sample.items():
            text = io.StringIO()
            writer = csv.DictWriter(text, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(row for row in rows if any(row.values()))
            feed.writestr(name + ".txt", text.getvalue())
    return raw.getvalue()


def fixtures():
    args = argparse.Namespace(command="departures", stop_id="6669", date=None)
    data = cli.read_feed(archive(json.loads(SAMPLE.read_text())), args, TODAY, {})
    assert data["meta"]["stop"]["stop_code"] == "16494"
    assert data["meta"]["total"] == 4 and data["results"][0]["route"] == "BEL"
    assert data["results"][0]["departure_time"] == "05:52:00"
    print("[PASS] fixture Belair weekday services")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["stops", "Belair Railway Station", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
        else:
            print("[FAIL]", error["message"])
            raise SystemExit(error["code"])
    else:
        assert result["meta"]["feed_version"] and result["results"][0]["stop_id"]
        print("[PASS] live stop search", result["meta"]["latest_data"])
