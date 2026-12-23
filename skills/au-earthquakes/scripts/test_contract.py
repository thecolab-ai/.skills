#!/usr/bin/env python3
"""Offline layer, filter, GeoJSON and outage checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, SAMPLE, cli, datetime, fixture_checks
from contract_test import audit_skill


def check(code, *args, data=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_json", return_value=data, side_effect=failure):
        clock.now.return_value = NOW
        assert cli.main(list(args)) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    assert check(0, "--json", "--min-magnitude", "3.5")["meta"]["returned"] == 1
    assert check(0, "--json", "--min-magnitude", "4")["results"] == []
    geo = check(0, "--bbox", "120,-18,130,-16", "--format", "geojson")
    point, = geo["features"]
    assert point["geometry"]["coordinates"] == [123.95742798, -16.90269661]
    check(2, "--bbox", "1,2,0,4", "--format=geojson")
    check(2, "--json", "--min-magnitude", "NaN")
    check(2, "--json", "--unknown")
    for patch_data in (dict(features=[]), dict(numberMatched=3), dict(links=[{"rel": "next"}]),
                       dict(timeStamp="2026-12-22T10:00:00Z"), dict(crs=None)):
        check(6, "--json", data={**SAMPLE, **patch_data})
    for key, value in (("preferred_magnitude", None), ("latitude", 5), ("display_flag", "N"),
                       ("origin_time", "2026-12-01T10:00:00Z"), ("event_id", "ga2026zhgzpr")):
        bad = deepcopy(SAMPLE)
        bad["features"][0]["properties"][key] = value
        check(6, "--json", data=bad)
    check(4, "--json", failure=cli.nzfetch.Blocked("403"))
    check(5, "--json", failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, "--json", failure=cli.nzfetch.RateLimited("429", retry_after="120"))["error"]["retry_after"] == "120"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
