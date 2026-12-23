#!/usr/bin/env python3
"""Check Adelaide predictions offline and check the live snapshot."""
import argparse
import time
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/updates.txt").read_text()
NOW = 1798026430


def fixtures():
    args = argparse.Namespace(stop_id="6665", route=None)
    data = cli.parse(SAMPLE, args, NOW, {})
    first, second = data["results"]
    assert first["predicted_arrival"] == "2026-12-23T22:25:28+10:30"
    assert second["predicted_arrival"] == "2026-12-23T22:26:53+10:30"
    assert data["meta"]["total"] == 7
    print("[PASS] fixture train predictions")


if __name__ == "__main__":
    fixtures()
    try:
        feed = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={cli.HOST}, timeout=18, max_bytes=12_000_000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
        raise SystemExit(0)
    now = int(time.time())
    data = cli.parse(feed, argparse.Namespace(stop_id=None, route=None), now, {})
    meta = data["meta"]
    assert meta["feed_trips"] == feed.count("entity {")
    assert meta["total"] == len(data["results"]) and 0 <= meta["feed_age_seconds"] <= cli.MAX_AGE
    assert all(r["stop_id"] and r["arrival_epoch"] > now for r in data["results"])
    print("[PASS] live feed", meta["latest_data"], meta["feed_trips"], "trips,", meta["total"], "future arrivals")
