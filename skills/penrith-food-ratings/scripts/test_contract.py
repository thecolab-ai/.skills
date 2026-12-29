#!/usr/bin/env python3
"""Council response layout with synthetic businesses and dates."""
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
ROW = PAGE["items"][0]


def run(*args, response=PAGE, code=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=[response]) as fetch:
        clock.now.return_value = datetime(2026, 12, 24)
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.SOURCE) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        assert result["meta"]["source_url"] == fetch.call_args.args[0]
    return result


def fixtures():
    assert run("--search", "tést–suburb")["results"][0]["address"] == "Shop 7 Example Street TEST SUBURB NSW 2000"
    data = run("--search", "test suburb", "--stars", "4")
    assert "search=test+suburb&start=0&rating=4" in data["meta"]["source_url"]
    assert not data["meta"]["partial"]
    row, = data["results"]
    assert row["address"] == "Shop 7 Example Street TEST SUBURB NSW 2000"
    assert row["inspection"] == "2026-10-12" and row["expiration"] == "2027-10-12" and row["stars"] == 4
    first = dict(PAGE, items=[dict(ROW, id=i) for i in range(50)], total=51)
    assert run(response=first)["meta"]["next_offset"] == 50
    last = dict(PAGE, start=50, total=51)
    assert run("--offset", "50", response=last)["meta"]["paging_complete"]
    old = dict(ROW, expiration="2026-12-24 00:00:00", created="2026-07-15 00:00:00")
    meta = run(response=dict(PAGE, items=[old]))["meta"]
    assert meta["partial"] and meta["expiration_reached_count"] == meta["older_records"] == 1


def hostile():
    for args in [("--search", " "), ("--offset", "1"), ("--stars", "2"), ("--offset", "-50")]:
        run(*args, code=2)
    empty = run("--search", "no match", response=dict(PAGE, items=PAGE["items"][:0], total=0))
    assert empty["results"] == [] and "No ratings listed" in empty["meta"]["warning"]
    from contract_test import assert_empty_text
    with patch.object(cli, "query", return_value=empty):
        assert_empty_text(cli.main, [], "Food safety status is unknown")
    # The council answers from 0 when nothing matches, whatever offset was asked for.
    past = run("--offset", "50", response=dict(PAGE, items=[], total=0))
    assert past["results"] == [] and past["meta"]["paging_complete"] and past["meta"]["next_offset"] is None
    run(response=dict(PAGE, items=[], total=0, start=50), code=6)
    run(response=dict(PAGE, items=[], total=0, error="Service unavailable"), code=6)
    run("--offset", "50", code=2)
    first = dict(PAGE, items=[dict(ROW, id=i) for i in range(50)], total=51)
    missed = run("--search", "509 High Street", response=first, code=2)
    assert "on this page" in missed["error"]["message"]
    meta = missed["meta"]
    assert meta["next_offset"] == 50 and meta["council_candidates"] == 51 and meta["nonmatching_count"] == 50
    assert not meta["partial"] and meta["skipped_count"] == 0
    err = io.StringIO()
    with patch.object(cli, "query", return_value=missed), redirect_stderr(err):
        assert cli.main(["--search", "509 High Street"]) == 2
    assert "next offset 50" in err.getvalue()
    mixed = dict(PAGE, items=[ROW, dict(ROW, name="Test Shop", id=2)], total=2)
    meta = run("--search", "bakery", response=mixed)["meta"]
    assert meta["returned"] == 1 and meta["nonmatching_count"] == 1 and not meta["partial"]
    run("--stars", "3", code=6)
    run(response=dict(PAGE, total=2), code=6)
    run(response=dict(PAGE, start=50, total=51), code=6)
    for bad in [None, dict(ROW, id=1, inspection="2027-10-12 00:00:00", inspection_formatted="12/10/27"),
                dict(ROW, id=1, rating=None), dict(ROW, id=1, inspection_formatted=""), ROW]:
        meta = run(response=dict(PAGE, items=[ROW, bad], total=2))["meta"]
        assert meta["partial"] and meta["returned"] == 1 and meta["skipped"][0]["position"] == 2
        run("--search", "no match", response=dict(PAGE, items=[ROW, bad], total=2), code=6)
    run(response=cli.nzfetch.Blocked("403"), code=4)
    run(response=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(response=limited, code=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
