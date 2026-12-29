#!/usr/bin/env python3
"""Check historical NSW GTFS-Flex samples and one live schedule."""
import argparse
import csv
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/flex.json"
TODAY = date(2026, 12, 23)


def archive(sample):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as feed:
        for name, rows in sample.items():
            if name == "locations.geojson":
                feed.writestr(name, json.dumps(rows))
                continue
            text = io.StringIO()
            writer = csv.DictWriter(text, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
            feed.writestr(name + ".txt", text.getvalue())
    return raw.getvalue()


def fixtures():
    raw = archive(json.loads(SAMPLE.read_text()))
    for route, day, count, start in [("D200", 23, 2, "06:00:00"), ("D200", 25, 2, "07:00:00"),
                                     ("D22", 23, 6, "08:15:00")]:
        args = argparse.Namespace(route=route, area=None, date=TODAY.replace(day=day))
        with zipfile.ZipFile(io.BytesIO(raw)) as feed:
            rows = cli.read_feed(feed, args, TODAY, {})["results"]
        assert len(rows) == count and rows[0]["origin"]["start"] == start
        print("[PASS] fixture", route, args.date, count)


if __name__ == "__main__":
    fixtures()
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["returned"] == len(result["results"]) > 0
    print("[PASS] live service day", result["meta"]["service_date"], result["meta"]["returned"])
