#!/usr/bin/env python3
"""GeoNet historical search tests with an excerpt of the WFS response."""
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
EMPTY = (SKILL / "tests/fixtures/empty.json").read_bytes()
DAY = "2011-02-22"


def read(*args, payload=SAMPLE, redirect=lambda url: url):
    def reply(url, **kwargs):
        if isinstance(payload, Exception):
            raise payload
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return body, "application/json", redirect(url)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        return cli.run([*args, "--json"])


def empty_search():
    args = ("2016-11-14", "--min-mag", "10")
    counted = dict(json.loads(EMPTY), numberMatched=0, numberReturned=0)
    assert read(*args, payload=counted)["meta"]["matches"] == 0
    assert read(*args, payload=dict(counted, numberMatched=False))["error"]["code"] == 6
    assert read(DAY, payload=dict(SAMPLE, error="offline"))["error"]["code"] == 6

    def canonical(url):
        pairs = parse_qsl(urlsplit(url).query)
        return cli.URL + "/?" + urlencode(pairs[::-1]).replace("+", "%20")

    for result in (read(*args, payload=EMPTY), read(*args, payload=EMPTY, redirect=canonical)):
        assert result["results"] == [] and result["meta"]["total_features"] == 0
    for redirect in (lambda url: cli.URL, lambda url: url.split("&cql_filter=")[0],
                     lambda url: url.replace("10.0", "1.0"), lambda url: url.replace("/ows", "/other"),
                     lambda url: url + "&cql_filter="):
        assert read(*args, payload=EMPTY, redirect=redirect)["error"]["code"] == 6
    for payload in (b"", b"<html>Maintenance</html>", dict(json.loads(EMPTY), error="offline"),
                    b'{"type":"FeatureCollection","features":[{}],"features":[]}',
                    dict(json.loads(EMPTY), next="page2"), dict(SAMPLE, features=[
                        {"type": "Feature", "properties": {"eventtype": "other"}}])):
        assert read(*args, payload=payload)["error"]["code"] == 6


def fixtures():
    result = read(DAY, "--min-mag", "4")
    meta = result["meta"]
    assert meta["start_utc"] == "2011-02-21T11:00:00.000Z" and meta["retrieved_at"].endswith("Z")
    assert meta["excluded_by_type"] == {"other": 2} and meta["matches"] == 2
    assert meta["latest_data"] == result["results"][0]["origin_utc"]
    quake = result["results"][1]
    assert quake["public_id"] == "3468575" and quake["origin_nz"].startswith("2011-02-22T12:51")
    assert quake["magnitude"] == 6.2 and quake["depth_km"] == 5.4143
    geo = read(DAY, "--bbox", "172,-44,173,-43", "--format", "geojson")
    assert geo["type"] == "FeatureCollection" and geo["features"][1]["properties"] == quake
    assert geo["features"][1]["geometry"]["coordinates"] == [172.67848, -43.58213]
    one, two = SAMPLE["features"][:2]
    special = dict(one, properties=dict(one["properties"], depth=-9, magnitude=-9))
    unknown = read(DAY, payload=dict(SAMPLE, features=[special]))["results"][0]
    assert unknown["depth_km"] is None and unknown["magnitude"] is None
    bad = dict(one, geometry=None)
    partial = read(DAY, payload=dict(SAMPLE, features=[bad, two]))
    assert partial["meta"]["partial"] and partial["results"] == [quake]
    assert partial["meta"]["skipped"][0]["public_id"] == "3468805"
    changed = dict(one, properties=dict(one["properties"], eventtype="Earthquake"))
    assert read(DAY, payload=dict(SAMPLE, features=[changed]))["error"]["code"] == 6
    deleted = dict(one, properties=dict(one["properties"], evaluationstatus="deleted"))
    unlocated = dict(one, geometry=None, properties=dict(one["properties"], eventtype="other"))
    mixed = read(DAY, payload=dict(SAMPLE, features=[two, unlocated]))
    assert mixed["meta"]["excluded_by_type"] == {"other": 1} and not mixed["meta"]["partial"]
    excluded = read(DAY, payload=dict(SAMPLE, features=[deleted]))
    assert excluded["results"] == [] and excluded["meta"]["excluded_by_type"] == {"deleted": 1}


def hostile():
    for day, start, end in [("2026-04-05", "11", "12"), ("2026-09-27", "12", "11")]:
        result = read(day, payload=EMPTY)
        assert not result["results"] and result["meta"]["paging_complete"]
        assert "No earthquakes listed" in result["meta"]["notice"]
        assert result["meta"]["start_utc"][11:13] == start
        assert result["meta"]["end_exclusive_utc"][11:13] == end
    for args in (["2023-02-29"], ["2999-01-01"], [DAY, "--end", "2012-02-22"],
                 [DAY, "--min-mag", "nan"], [DAY, "--bbox", "171,-42,170,-41"]):
        assert read(*args)["error"]["code"] == 2
    for bad in ({}, dict(SAMPLE, next="page2"), dict(SAMPLE, features=SAMPLE["features"] * 126),
                dict(SAMPLE, totalFeatures=99), dict(SAMPLE, features=[{"properties": {}}])):
        assert read(DAY, payload=bad)["error"]["code"] == 6
    assert read("2011-02-23")["error"]["code"] == 6
    assert read(DAY, payload=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert read(DAY, payload=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    limited = read(DAY, payload=cli.nzfetch.RateLimited("429", retry_after="90"))
    assert limited["error"]["retry_after"] == "90"


if __name__ == "__main__":
    fixtures()
    empty_search()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
