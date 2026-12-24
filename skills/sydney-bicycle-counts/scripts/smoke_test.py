#!/usr/bin/env python3
"""Exercise the Sydney bicycle survey fixtures and one public survey."""
import argparse
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    data, sites = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def run(code=0, flags="", table=data, locations=sites, period="2018-10", error=None):
        output = io.StringIO()
        replies = [{"count": len(table["features"])}, table, {"count": len(locations["features"])}, locations]
        argv = ["--survey", period, *flags.split()]
        if "--format" not in flags:
            argv.append("--json")
        with patch.object(cli.nzfetch, "fetch_json", side_effect=error or replies), redirect_stdout(output):
            assert cli.main(argv) == code, output.getvalue()
        answer = json.loads(output.getvalue())
        assert answer["meta"]["source_url"] == cli.DATA and answer["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert answer["error"]["code"] == code and not answer["results"]
        return answer

    answer = run(flags="--site 25 --format json")
    assert answer["results"][0]["peak_total"] == 40 and answer["results"][0]["hourly_cyclists"]["06:00"] == 5
    assert answer["meta"]["total_verified"] == 2 and not answer["meta"]["partial"]
    assert run(flags="--street CASTLEREAGH --format=json")["results"][0]["peak_total"] == 752
    geo = run(flags="--bbox 151.2086,-33.8783,151.2087,-33.8782 --format geojson")
    assert geo["features"][0]["geometry"]["coordinates"] == [151.20860665899602, -33.87827309886843]
    for args in ("--site 42", "--street missing", "--bbox 3,2,1,0", "--other"):
        run(2, args)
    run(2, period="2018-03")
    run(2, period="2018-06")
    run(2, error=[{"count": 0}])
    for damaged in (dict(data, exceededTransferLimit=True), dict(data, fields=data["fields"][:-1]),
                    dict(data, nextPage="x"), dict(data, error={"code": 500})):
        run(6, table=damaged)
    run(6, error=[{"count": 3}, data])
    run(6, locations=dict(sites, spatialReference={"wkid": 3857}))
    future = deepcopy(data)
    for f in future["features"]:
        f["attributes"]["Year"] = 9999
    run(6, table=future, period="9999-10")
    for broken in ({"Time_0600": None}, {"TotalCount": 753}, {"Year": 2017}, {"Month": "new"}):
        damaged = deepcopy(data)
        damaged["features"][0]["attributes"].update(broken)
        partial = run(table=damaged)["meta"]
        assert partial["partial"] and partial["returned"] == partial["skipped_count"] == 1
        assert "site 2:" in partial["skipped"][0]
    for key, source in (("table", data), ("locations", sites)):
        damaged = deepcopy(source)
        damaged["features"].append(damaged["features"][0])
        partial = run(**{key: damaged})
        assert partial["meta"]["partial"] and [r["site"] for r in partial["results"]] == [25]
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after=12))["error"]["retry_after"] == 12


if __name__ == "__main__":
    exercise_fixtures()
    try:
        answer = cli.lookup(argparse.Namespace(survey="2026-10", street=None, site=None, bbox=None, format="json"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert answer["results"] and answer["meta"]["paging_complete"]
        print("[PASS]", len(answer["results"]), "sites", answer["meta"]["latest_data"])
