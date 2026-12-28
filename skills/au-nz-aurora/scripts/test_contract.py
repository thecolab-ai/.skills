#!/usr/bin/env python3
"""Offline OVATION grid checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
REAL = {(x, y): v for x, y, v in PAGE["coordinates"]}
GRID = [[x, y, REAL.get((x, y), 3)] for x in range(360) for y in range(-90, 91)]
FULL = dict(PAGE, coordinates=GRID)
POINT = ("--point", "147.33", "-42.88")
BOX = ("--bbox", "158,-56,160,-54")


def run(*args, code=0, response=FULL, final=cli.URL):
    out = io.StringIO()
    argv = list(args) if "--format" in args else [*args, "--json"]
    reply = (json.dumps(response).encode(), "application/json", final) if isinstance(response, dict) else response
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 14, 3, tzinfo=timezone.utc)
        assert cli.main(argv) == code
        assert fetch.call_count == (0 if code == 2 else 1)
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    run(*POINT, code=6, final=cli.URL.replace("latest", "archive"))
    run(*POINT, code=6, response=dict(PAGE, coordinates=[]))
    point = run(*POINT, final=cli.URL + "/")
    assert point["meta"]["latest_data"] == PAGE["Observation Time"]
    assert point["meta"]["forecast_time"] == PAGE["Forecast Time"]
    assert point["results"] == [dict(longitude=147, latitude=-43, aurora=1)]
    assert run("--point", "168.35", "-46.41")["results"][0]["aurora"] == 0
    assert run("--point", "-176.55", "-43.95")["results"][0]["aurora"] == 0
    for lon in ("180", "-180"):
        assert run("--point", lon, "-44")["results"][0]["longitude"] == int(lon)
    geo = run(*BOX, "--format", "geojson")
    assert geo["meta"]["total"] == len(geo["features"]) == 9 and geo["meta"]["paging_complete"]
    for feature in geo["features"]:
        assert feature["properties"]["aurora"] == REAL[tuple(feature["geometry"]["coordinates"])]


def hostile():
    for args in [(), (*POINT, *BOX), ("--point", "nan", "-37"), ("--point", "-37", "144"),
                 ("--bbox", "142,-37,153,-36"), ("--bbox", "142.1,-37,142.8,-36"), ("--bad",)]:
        run(*args, code=2)
    assert "Old forecast" in run(*POINT, response={**FULL, "Observation Time": "2026-12-23T13:30:00Z"})["meta"]["warning"]
    for field, value in [("Forecast Time", "2026-12-23T13:56:00Z"),
                         ("Forecast Time", "2026-12-23T16:30:00Z"),
                         ("Data Format", "other"), ("coordinates", GRID[:-1]),
                         ("coordinates", [GRID[1]] + GRID[1:]),
                         ("error", "unavailable")]:
        run(*POINT, code=6, response={**FULL, field: value})
    broken = GRID.copy()
    broken[0] = [0, -90, None]
    partial = run(*POINT, response=dict(FULL, coordinates=broken))
    assert partial["meta"]["partial"] and partial["meta"]["returned"] == 1
    assert partial["meta"]["skipped_count"] == 1 and "0, -90" in partial["meta"]["skipped"][0]
    broken[1] = None
    broken[2] = ["bad", 10, 0]
    broken[158 * 181 + 34] = [158, -56, 101]
    grid = dict(FULL, coordinates=broken)
    geo = run(*BOX, "--format", "geojson", response=grid)
    assert geo["meta"]["total"] == 9 and geo["meta"]["returned"] == len(geo["features"]) == 8
    assert geo["meta"]["skipped_count"] == 4 and "158, -56" in geo["meta"]["skipped"][-1]
    assert all(f["geometry"]["coordinates"] != [158, -56] for f in geo["features"])
    run("--point", "158", "-56", code=6, response=grid)
    with redirect_stdout(io.StringIO()) as out, patch.object(cli, "query", return_value=partial):
        assert cli.main(POINT) == 0
    assert "Skipped 1" in out.getvalue() and "0, -90" in out.getvalue()
    past = run(*POINT, response={**FULL, "Forecast Time": PAGE["Observation Time"]})
    assert "has passed" in past["meta"]["warning"]
    run(*POINT, code=4, response=cli.nzfetch.Blocked("403"))
    run(*POINT, code=5, response=cli.nzfetch.FetchError("timeout"))
    run(*POINT, code=6, response=cli.nzfetch.UnexpectedReply("HTTP 404"))
    error = run(*POINT, code=4, response=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert error["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
