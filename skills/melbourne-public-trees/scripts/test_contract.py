#!/usr/bin/env python3
"""Offline tests for source fields, page boundaries and WGS84 positions."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from smoke_test import CAT, PAGE, ROWS, fixture
from contract_test import audit_skill

BOX = ("--bbox", "144.9,-37.9,145,-37.7")


def run(expected, args=BOX, pages=(CAT, PAGE)):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=pages) as fetch, redirect_stdout(StringIO()) as out:
        assert cli.main([*args, "--json"]) == expected
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert doc["error"]["code"] == expected and not doc["results"]
    return doc, [parse_qs(urlsplit(x.args[0]).query) for x in fetch.call_args_list[1:]]


def checks():
    fixture()
    doc, queries = run(0)
    assert doc["results"][0]["precinct"] == "Carlton" and "stale" in doc["meta"]["warning"]
    assert queries[0]["where"] == ["in_bbox(geolocation,-37.9,144.9,-37.7,145.0)"]
    geo, _ = run(0, (*BOX, "--format", "geojson"))
    assert geo["type"] == "FeatureCollection" and len(geo["features"]) == 3
    assert geo["features"][0]["geometry"]["coordinates"] == [144.968114, -37.80498629]
    single = dict(ROWS[0], date_planted=None, year_planted=None, geolocation=None)
    doc, args = run(0, ("--id", "1023218"), (CAT, dict(total_count=1, results=[single])))
    assert args[0]["where"] == ['com_id="1023218"'] and doc["results"][0]["date_planted"] is None
    for args in [(), ("--id", ""), ("--id", "abc"), (*BOX, "--id", "42"),
                 ("--bbox", "1,nan,3,4"), ("--bbox", "3,2,1,1")]:
        run(2, args, ())
    empty, _ = run(0, pages=(CAT, dict(total_count=0, results=[])))
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    none = deepcopy(CAT)
    none["metas"]["default"]["records_count"] = 0
    assert run(0, pages=(none, dict(total_count=0, results=[])))[0]["results"] == []
    run(6, pages=(none, PAGE))
    none["metas"]["default"]["records_count"] = None
    run(6, pages=(none,))
    run(6, pages=(CAT, dict(total_count=0, results=[], error="unavailable")))
    run(2, pages=(CAT, dict(total_count=501, results=ROWS)))
    run(6, pages=(CAT, dict(total_count=4, results=ROWS)))
    with patch.object(cli, "LIMIT", 2):
        first = dict(total_count=3, results=ROWS[:2])
        doc, qs = run(0, pages=(CAT, first, dict(total_count=3, results=ROWS[2:])))
        assert doc["meta"]["paging_complete"] and qs[1]["offset"] == ["2"]
        run(6, pages=(CAT, first, dict(total_count=4, results=ROWS[2:])))
        run(6, pages=(CAT, first, dict(total_count=3, results=[])))
    run(6, pages=(dict(CAT, fields=[]),))
    bad = deepcopy(CAT)
    bad["metas"]["default"]["data_processed"] = "2099-01-01T00:00:00Z"
    run(6, pages=(bad,))
    for row in [single, dict(ROWS[0], geolocation=dict(lon=0, lat=0)),
                dict(ROWS[0], date_planted="bad"), ROWS[1], None]:
        doc, _ = run(0, pages=(CAT, dict(total_count=3, results=[row, *ROWS[1:]])))
        meta = doc["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 2
    run(4, pages=(cli.nzfetch.Blocked("403"),))
    run(5, pages=(CAT, cli.nzfetch.FetchError("timeout")))
    doc, _ = run(4, pages=(CAT, cli.nzfetch.RateLimited("429", retry_after="30")))
    assert doc["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["inventory", "geolocation", "paging", "partial", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
