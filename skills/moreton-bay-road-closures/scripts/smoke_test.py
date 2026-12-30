#!/usr/bin/env python3
"""Check point boundaries, local dates, incomplete layers and live counts."""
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


def run(code, *args, data=SAMPLE, count=5):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_json", side_effect=[{"count": count}, data]):
        clock.now.return_value = datetime(2026, 12, 23, 11, 40, tzinfo=timezone.utc)
        assert cli.main(args) == code, out.getvalue()
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def exercise_fixtures():
    data = run(0, "--road", "james", "--status", "closed", "--format", "json")
    assert data["meta"]["returned"] == 3 and data["meta"]["stale_count"] == 3
    assert data["meta"]["latest_data"] == "2026-12-23T20:40:00+10:00"
    assert [r["age_minutes"] for r in data["results"]] == [60, 60, 65]
    data = run(0, "--suburb", "Bongaree", "--json")
    assert data["meta"]["undated"] == 1 and "latest_data" not in data["meta"]
    assert data["results"][0]["stale"] is None
    data = run(0, "--bbox", "152.823,-27.106,152.826,-27.103", "--format=geojson")
    assert len(data["features"]) == 3
    assert data["features"][0]["geometry"]["coordinates"] == [152.8240035870517, -27.10334750985795]
    assert run(0, "--format=json")["meta"]["total"] == 5
    for name in ("--road", "--status", "--suburb", "--bbox"):
        run(2, name, "missing", "--format=json")
    for count in (0, 4, 2001):
        run(6, "--json", count=count)
    for bad in (dict(SAMPLE, fields=[]), dict(SAMPLE, next=2), dict(SAMPLE, exceededTransferLimit=True),
                dict(SAMPLE, features=[]), dict(SAMPLE, error={})):
        run(6, "--json", data=bad)
    for k, v in (("OBJECTID", 647), ("STATUS", ""), ("UPDATETIME", 1999999999999), ("ROAD", None)):
        bad = deepcopy(SAMPLE)
        bad["features"][0]["attributes"][k] = v
        if k == "OBJECTID":
            run(6, "--json", data=bad)
        else:
            assert run(0, "--json", data=bad)["meta"]["skipped_count"] == 1
    run(4, "--json", data=cli.nzfetch.Blocked("403"))
    run(5, "--json", data=cli.nzfetch.FetchError("timeout"))
    data = run(4, "--json", data=cli.nzfetch.RateLimited("429", retry_after="30"))
    assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(road=None, suburb=None, status=None, bbox=None, format="json"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
        print("[PASS]", len(data["results"]), "points,", data["meta"]["undated"], "undated")
