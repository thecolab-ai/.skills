#!/usr/bin/env python3
"""Offline fireball lookup tests using a trimmed NASA/JPL response."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
EMPTY = json.loads((ROOT / "tests/fixtures/empty.json").read_text())


def run(*args, response=PAGE, code=0, final=cli.URL):
    reply = response if isinstance(response, Exception) else (json.dumps(response).encode(), "application/json", final)
    out = io.StringIO()
    argv = list(args) if "--format" in args else [*args, "--json"]
    with TemporaryDirectory() as tmp, patch.object(cli, "CACHE", Path(tmp) / "data.json"), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
        clock.now.return_value = NOW
        assert cli.main(argv) == code
        assert fetch.call_count == (0 if code == 2 else 1)
        if not code:
            assert fetch.call_args.kwargs["headers"]["User-Agent"] == cli.UA
            assert json.dumps(cli.query(argv), ensure_ascii=False) == out.getvalue().strip()
            assert cli.cached(NOW + cli.timedelta(days=1)) is None
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    old = run(response=dict(PAGE, data=PAGE["data"][3:], count="3"))
    assert "365 days" in old["meta"]["warning"]
    data = run()
    meta = data["meta"]
    assert meta["catalogue_count"] == 6 and meta["unlocated_count"] == 1
    assert meta["total"] == 3 and not meta["partial"] and meta["paging_complete"]
    assert meta["latest_data"] == "2026-10-04T03:14:45Z" and data["results"][0]["speed_km_s"] == 71.1
    row, = run("--year", "2025", "--bbox", "110,-45,154,-10")["results"]
    assert row == dict(peak_utc="2025-04-21T09:27:34Z", longitude=151.6, latitude=-29.1,
                       radiated_energy_1e10_j=2.3, impact_energy_kt=0.082, altitude_km=41, speed_km_s=None)
    feature, = run("--bbox=-180,-48,-175,-40", "--format", "geojson")["features"]
    assert feature["geometry"]["coordinates"] == [-179.3, -46.3]
    assert "No matching" in run("--year", "2013")["meta"]["message"]


def hostile():
    for args in [("--year", "2027"), ("--year", "1970"), ("--year", "unknown"),
                 ("--bbox", "100,-20,150,-15"), ("--bbox", "110,-50,154,nan"), ("--bad",)]:
        run(*args, code=2)
    empty = run(response=EMPTY)
    assert run("--format", "geojson", response=EMPTY)["features"] == []
    run(response=EMPTY, code=6, final=cli.URL + "?limit=1")
    run(response=EMPTY, final=cli.URL + "/")
    for bad in (dict(PAGE, data=[], count="0"), dict(EMPTY, error="offline"), {"count": "0"},
                dict(EMPTY, count=0), dict(EMPTY, signature={}), dict(EMPTY, count="1")):
        run(response=bad, code=6)
    assert empty["results"] == [] and "No reports listed" in empty["meta"]["warning"]
    reply = json.dumps(EMPTY).encode(), "application/json", cli.URL
    with patch.object(cli, "cached", return_value=None), patch.object(cli, "save"), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No reports listed" in out.getvalue()
    run("--year", "2013", response=dict(PAGE, next="page2"), code=6)
    damaged = deepcopy(PAGE)
    damaged["data"][2][5] = "nan"
    run("--year", "2025", "--bbox", "110,-45,154,-10", response=damaged, code=6)
    for bad in [dict(PAGE, fields=[]), dict(PAGE, count="7"), dict(PAGE, signature={}),
                dict(PAGE, data=[], count="1")]:
        run(response=bad, code=6)
    for i, bad in [(0, "2035-01-02 00:01:02"), (5, "nan"), (6, "X"), (2, None), (3, "-20")]:
        page = deepcopy(PAGE)
        page["data"][1][i] = bad
        meta = run(response=page)["meta"]
        assert meta["partial"] and meta["skipped"][0]["index"] == 1 and meta["total"] == 2
    run(response=cli.nzfetch.Blocked("403"), code=4)
    run(response=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="45")
    assert run(response=limited, code=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
