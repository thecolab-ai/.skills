#!/usr/bin/env python3
"""Exercise all public pass tables and reduced local fixtures."""
from datetime import datetime, timezone
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(park):
    return (f'<html><link rel="canonical" href="{cli.URLS[park]}"/>'
            '<script type="application/ld+json">{"dateModified":"2026-11-02T00:00:00+00:00"}</script>'
            f'<main id="content">{SAMPLE[park]}</main></html>')


def fixture():
    for park, count in (("uluru", 4), ("kakadu", 8), ("booderee", 4)):
        rows, stamp, rules, notices = cli.parse(page(park), park, datetime(2026, 12, 1, tzinfo=timezone.utc))
        assert len(rows) == count and stamp.startswith("2026-11") and rules
        assert all(r["charge"] for r in rows)
        if park == "uluru":
            assert rows[0]["applies_to"] == rows[1]["applies_to"] and not notices
        elif park == "booderee":
            assert rows[1]["charge"] == "$2 per pass" and "closed" in notices[0]
        else:
            assert rows[3]["charge"] == "$1.50 per pass" and "October 2026" in notices[0]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture reduced pass tables")
    for park in cli.URLS:
        data = cli.lookup([park])
        if "error" in data and data["error"]["code"] in (4, 5):
            print("[SKIP]", park, data["error"]["message"])
            continue
        assert "error" not in data, data.get("error")
        meta = data["meta"]
        assert meta["total"] == len(data["results"]) > 0 and not meta["partial"]
        assert meta["conditions"] and meta["latest_data"]
        print("[PASS] live", park, meta["total"], "entries")
