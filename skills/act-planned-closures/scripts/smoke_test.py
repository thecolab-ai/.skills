#!/usr/bin/env python3
"""Check plan windows, local dates, incomplete layers and live counts."""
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


def run(code, *args, data=None, count=2):
    if data is None:
        data = SAMPLE[args[0]]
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
    data = run(0, "road", "--street", "windsor", "--format", "json")
    assert data["meta"]["licence"] == "CC BY-SA 4.0" and data["meta"]["returned"] == 1
    assert data["results"][0]["starts_at"] == "2024-10-14T01:00:00+11:00"
    data = run(0, "footpath", "--suburb", "BARTON", "--format=json")
    assert data["meta"]["licence"] == "CC BY 4.0" and data["meta"]["returned"] == 2
    assert data["results"][0]["starts_at"] == "2024-09-09T07:00:00+10:00"
    assert "National Circuit" in data["results"][0]["closure_text"]
    data = run(0, "road", "--bbox", "149.131,-35.308,149.133,-35.307", "--format=geojson")
    assert len(data["features"]) == 1 and data["features"][0]["properties"]["object_id"] == 21211
    locations = deepcopy(SAMPLE["road"])
    fields = locations["features"][0]["attributes"]
    fields["suburb1"] = "O_CONNOR"
    fields[cli.fields("road")[3]] = "Scott’s Crossing"
    for name in ("O'Connor", "O Connor", "O_CONNOR"):
        result = run(0, "road", "--street", "Scott's Crossing", "--suburb", name, "--json", data=locations)
        assert result["results"][0]["suburb"] == "O_CONNOR"
    midnight = deepcopy(SAMPLE["road"])
    midnight["features"][1]["attributes"]["endTimeClosure"] = 1799499600000
    run(0, "road", "--street", "Windsor", "--date", "2027-01-09", "--json", data=midnight)
    run(2, "road", "--street", "Windsor", "--date", "2027-01-10", "--json", data=midnight)
    for name in ("--street", "--date", "--suburb", "--bbox"):
        run(2, "road", name, "missing", "--format=json")
    for count in (0, 4, 2001):
        run(6, "road", "--json", count=count)
    sample = SAMPLE["road"]
    for bad in (dict(sample, fields=[]), dict(sample, next=2), dict(sample, exceededTransferLimit=True),
                dict(sample, features=[]), dict(sample, error={})):
        run(6, "road", "--json", data=bad)
    for kind in cli.LAYERS:
        damaged = deepcopy(SAMPLE[kind])
        attr = damaged["features"][0]["attributes"]
        attr[cli.fields(kind)[4]] = None
        result = run(0, kind, "--json", data=damaged)
        assert any(row["reason"] is None for row in result["results"])
        assert str(attr["objectid"]) in result["meta"]["warning"]
    duplicate = deepcopy(sample)
    duplicate["features"][0]["attributes"]["objectid"] = 21211
    run(6, "road", "--json", data=duplicate)
    for k, v in (("roadsClosed", ""), ("startTimeClosure", 1999999999999), ("type", None)):
        bad = deepcopy(sample)
        bad["features"][0]["attributes"][k] = v
        result = run(0, "road", "--json", data=bad)
        assert result["meta"]["skipped_count"] == 1 and len(result["results"]) == 1
        bad["features"][1]["attributes"]["type"] = None
        run(6, "road", "--json", data=bad)
    run(4, "road", "--json", data=cli.nzfetch.Blocked("403"))
    run(5, "road", "--json", data=cli.nzfetch.FetchError("timeout"))
    data = run(4, "road", "--json", data=cli.nzfetch.RateLimited("429", retry_after="30"))
    assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    exercise_fixtures()
    for kind in cli.LAYERS:
        args = argparse.Namespace(kind=kind, street=None, suburb=None, date=None, bbox=None, format="json")
        try:
            data = cli.lookup(args)
        except cli.nzfetch.FetchError as exc:
            print("[SKIP] network error", exc)
            break
        assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
        print("[PASS]", kind, len(data["results"]), "plans")
