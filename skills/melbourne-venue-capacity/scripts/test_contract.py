#!/usr/bin/env python3
"""Verify annual coverage, independent measures and unlocated records."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import run_contract_test

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def run(*args, table="seats", year="2025", rows=None, failure=None, count=None):
    if rows is None:
        rows = DATA[table]
    info = {"total_count": len(rows) if count is None else count, "results": rows[:1]}
    with patch.object(cli, "fetch", side_effect=[failure or info, rows]):
        return cli.lookup([table, year, *args])


def checks():
    seats = run("--search", "princes WALK", "--area", "melbourne (CBD)")
    assert [r["number_of_seats"] for r in seats["results"]] == [285, 20]
    assert run("--search", "riverland", table="patrons")["results"][0]["number_of_patrons"] == 300
    feature, = run("--format", "geojson", "--seating", "indoor", "--bbox", "144,-38,145,-37")["features"]
    assert feature["geometry"]["coordinates"][0] > 144 and feature["properties"]["number_of_seats"] == 20
    assert run("--format", "geojson", rows=DATA["missing"], year="2002")["features"][0]["geometry"] is None
    outdoor, indoor = DATA["seats"]
    sample = dict(outdoor, trading_name="Ronnie’s Café")
    assert run("--search", "Ronnie's Cafe", rows=[sample])["results"][0]["trading_name"] == "Ronnie’s Café"
    mix = run("--bbox", "144,-38,145,-37", rows=[outdoor, dict(indoor, latitude=None)])
    assert mix["meta"]["partial"] and mix["meta"]["skipped"] == 1 and len(mix["results"]) == 1
    invalid = run(rows=[dict(indoor, number_of_seats=-1), outdoor])
    assert invalid["meta"]["partial"] and "Riverland Bar" in invalid["meta"]["notice"]
    assert invalid["results"][0]["number_of_seats"] == 285
    values = run(rows=[dict(indoor, number_of_seats=None), dict(outdoor, number_of_seats=0)])
    assert [r["number_of_seats"] for r in values["results"]] == [None, 0]
    for args in (["--area", "unknown"], ["--search", ""], ["--seating", "other"], ["--bbox", "1,3,2,1"]):
        assert run(*args)["error"]["code"] == 2
    assert run("--seating", "indoor", table="patrons")["error"]["code"] == 2
    unread = [dict(indoor, number_of_seats=-1), outdoor]
    assert run("--search", "zzqxv", rows=unread)["error"]["code"] == 6
    assert run("--bbox", "150,-38,151,-37", rows=[outdoor, dict(indoor, latitude=None)])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_json", return_value=dict(total_count=0, results=[], error="unavailable")):
        assert cli.lookup(["seats", "2025"])["error"]["code"] == 6
    empty = run(rows=[])
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    assert run(count=3)["error"]["code"] == 6
    assert run(rows=[{}])["error"]["code"] == 6
    assert run(year="2024")["error"]["code"] == 6
    assert run(failure=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert run(failure=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    limited = run(failure=cli.nzfetch.RateLimited("429", retry_after="20"))
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    checks()
    sys.exit(run_contract_test(ROOT))
