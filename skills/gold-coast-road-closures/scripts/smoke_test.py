#!/usr/bin/env python3
"""Verify split pages, unknown dates, line intersections and live layer coverage."""
import argparse
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
VERSION = {"editingInfo": {"dataLastEditDate": 1797797831818}, "dateFieldsTimeReference": {"timeZone": "UTC"}}


def run(code, *args, pages=SAMPLE, final=VERSION):
    out = io.StringIO()
    index = {"objectIds": [5, 1, 1041, 1116]}
    with patch.object(cli, "PAGE", 2), patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_page", side_effect=[VERSION, index, *pages, final]), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def exercise_fixtures():
    data = run(0, "--format=json")
    assert data["meta"]["total"] == 4 and data["meta"]["unmapped"] == 1
    assert data["results"][0]["finish_date"] is None and data["results"][1]["street"] is None
    data = run(0, "--reference", "trce/2026/202", "--json")
    r, = data["results"]
    assert r["operation_times"] == "19:30 - 01:00" and r["start_date"] == "2026-12-31"
    assert r["future_start"] and r["source_active"] == "Yes"
    r, = run(0, "--street", "Jefferson", "--suburb", "Palm Beach", "--format", "json")["results"]
    assert r["suspect_start"] and r["start_date"] is None and r["finish_date"] == "2027-02-16"
    data = run(0, "--bbox", "153.4289,-28.002,153.4291,-28.0018", "--format", "geojson")
    assert data["features"][0]["properties"]["street"] == "Cavill Avenue"
    assert run(0, "--format=geojson")["features"][1]["geometry"] is None
    for name in ("--street", "--reference", "--suburb", "--bbox"):
        run(2, name, "missing", "--format=json")
    first, last = SAMPLE
    bad_id = deepcopy(first)
    bad_id["features"][0]["attributes"]["OBJECTID"] = True
    run(6, "--json", pages=[bad_id, last])
    for bad in (dict(last, fields=[]), dict(last, next=2), dict(last, exceededTransferLimit=True),
                dict(last, features=[]), dict(last, error={}), first):
        run(6, "--json", pages=[first, bad])
    bad = deepcopy(last)
    bad["features"][0]["geometry"]["paths"] = []
    assert run(0, "--json", pages=[first, bad])["meta"]["skipped_count"] == 1
    run(6, "--json", final=dict(VERSION, editingInfo={"dataLastEditDate": 1797797831819}))
    run(4, "--json", pages=[cli.nzfetch.Blocked("403")])
    run(5, "--json", pages=[cli.nzfetch.FetchError("timeout")])
    data = run(4, "--json", pages=[first, cli.nzfetch.RateLimited("429", retry_after="30")])
    assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        args = argparse.Namespace(street=None, suburb=None, reference=None, extent=None, category=None, bbox=None, format="json")
        data = cli.lookup(args)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
        print("[PASS]", len(data["results"]), "sections,", data["meta"]["unmapped"], "unmapped")
