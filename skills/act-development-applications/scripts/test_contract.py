#!/usr/bin/env python3
"""Verify ACT list boundaries, filters and pagination without network access."""
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

FIXTURES = ROOT / "tests/fixtures"
EMPTY = json.loads((FIXTURES / "empty.json").read_text())
ZERO = json.loads((FIXTURES / "empty-count.json").read_text())


def run(name, *args, page=None, count=2, code=0, responses=None):
    sample = SAMPLES[name]
    if responses is None:
        responses = [sample["layer"], {"count": count}, page or {"features": sample["features"]}]
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_json", side_effect=responses):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        assert cli.main(["search", name, "--division", "Dickson", *args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    completed = run("completed")
    assert completed["results"][0]["DECISION_DATE"] == "2026-12-17"
    assert completed["results"][0]["DECISION"] == "Approval Conditional"
    assert completed["results"][1]["ACTUAL_FINISH_DATE"] is None
    assert completed["meta"]["paging_complete"]
    rows = SAMPLES["active"]["features"]
    active = run("active", "--section", "11", "--block", "7")
    assert active["meta"]["distinct_das_on_page"] == 1
    assert [r["SUBCLASS"] for r in active["results"]] == ["NEW DEVELOPMENT", "MULTI DWELLING"]
    first = run("active", "--limit", "1", page={"features": rows[:1], "exceededTransferLimit": True})
    assert first["meta"]["next_offset"] == 1
    last = run("active", "--offset", "1", page={"features": rows[1:]})
    assert last["meta"]["next_offset"] is None
    assert last["results"][0]["DA_NUMBER"] == 202645487
    with patch.object(cli, "request", return_value={"count": 0}) as request, \
            patch.object(cli, "updated", return_value=("2026-12-23", False)):
        cli.query(["search", "active", "--division", "O'Connor"])
        assert request.call_args.kwargs["where"] == "DIVISION = 'O''CONNOR'"
        cli.query(["search", "completed", "--da", "202645758"])
        assert request.call_args.kwargs["where"] == "DA_NUMBER = 202645758"


def hostile():
    rows = SAMPLES["active"]["features"]
    run("active", "--section", "99", code=6)
    run("completed", count=0, code=6)
    run("completed", "--offset", "1", count=0, code=2)
    run("active", "--offset", "2", code=2)
    run("active", "--limit", "0", code=2, responses=[])
    run("active", page={"features": rows[:1]}, code=6)
    run("active", page={"features": rows, "exceededTransferLimit": True}, code=6)
    run("active", page={"features": rows[:1] * 2}, code=6)
    # An unreadable description must not hide a broken sort or ignored filter.
    broken = dict(attributes=dict(rows[0]["attributes"], SUBCLASS=42))
    run("active", page={"features": [rows[1], broken]}, code=6)
    foreign = dict(attributes=dict(broken["attributes"], DIVISION="BRADDON"))
    run("active", page={"features": [foreign, rows[1]]}, code=6)
    run("active", page={"features": rows[::-1]}, code=6)
    run("completed", page={"features": SAMPLES["completed"]["features"][::-1]}, code=6)
    run("active", page={"features": [{"attributes": {}}] * 2}, code=6)
    run("active", responses=[{"error": {"code": 500}}], code=5)
    run("active", responses=[cli.nzfetch.Blocked("403")], code=4)
    error = run("completed", code=4, responses=[cli.nzfetch.RateLimited("429", retry_after="45")])
    assert error["error"]["retry_after"] == "45"
    with patch.object(cli, "fetch_json", side_effect=AssertionError):
        for args in [["--division", ""], ["--da", "20a"], ["--da", "123", "--section", "1"],
                     ["--division", "Dickson", "--block", "1"], ["--division", "%"]]:
            assert cli.query(["search", "completed", *args])["error"]["code"] == 2
    stamp, stale = cli.updated(SAMPLES["completed"]["layer"], datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert stamp and stale


def check_empty_results():
    sample = SAMPLES["completed"]
    responses = [sample["layer"], ZERO, EMPTY]
    run("active", count=0, page=EMPTY)
    run("active", count=0, page={"features": []}, code=6)
    run("completed", count=0, page=dict(EMPTY, nextPage=2), code=6)
    run("completed", responses=[sample["layer"], dict(ZERO, nextPage=2), EMPTY], code=6)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=responses), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["search", "completed", "--division", "Dickson", *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No matching applications listed" in out.getvalue()


def check_redirects():
    layer = cli.ROOT + "/ACTGOV_ACTIVE_DEVELOPMENT_APPLICATIONS/FeatureServer/0"
    url = layer + "/query?f=json&where=1%3D0"
    canonical = layer + "/query/?where=1=0&f=json"
    body = (FIXTURES / "empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "application/json", canonical
        assert cli.fetch_json(url) == EMPTY
        for final in (layer + "/query", layer + "/query?f=json", url.replace("1%3D0", "1%3D1"),
                      url.replace("/query", "/other"), url + "&where=1%3D1"):
            fetch.return_value = body, "application/json", final
            with unittest.TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_json(url)
        for bad in (b"", b"Maintenance", b'{"nextPage":2}'):
            fetch.return_value = bad, "application/json", url
            with unittest.TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


def check_names_and_partial_pages():
    for name, expected in [("O’Connor", "O'CONNOR"), ("OMalley", "O'MALLEY"), ("Rēd–Hill", "RED HILL")]:
        _, filters = cli.arguments(["search", "active", "--division", name])
        assert filters == {"DIVISION": expected}
    assert cli.arguments(["search", "completed", "--da", "DA–202645758"])[1] == {"DA_NUMBER": 202645758}
    first, second = SAMPLES["completed"]["features"]
    good = dict(first["attributes"], BLOCK_KEY=11020040084, ACTIVITY=89, STATUS=10)
    for bad, label in [({}, "row 2"), (dict(second["attributes"], DECISION_DATE="bad"), "OBJECTID 146827"),
                       (dict(second["attributes"], DECISION="\ufffd"), "OBJECTID 146827")]:
        page = dict(features=[dict(attributes=good), dict(attributes=bad)], exceededTransferLimit=True)
        data = run("completed", "--limit", "2", count=3, page=page)
        row, = data["results"]
        assert (row["BLOCK_KEY"], row["ACTIVITY"], row["STATUS"]) == (11020040084, 89, 10)
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"] == [label] and m["skip_reasons"][label]
        assert m["next_offset"] == 2 and m["returned"] == m["distinct_das_on_page"] == 1
        with patch.object(cli, "query", return_value=data), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["search", "completed", "--division", "Dickson"]) == 0
        assert "skipped 1" in out.getvalue() and label in out.getvalue() and "BLOCK_KEY: 11020040084" in out.getvalue()


if __name__ == "__main__":
    check_redirects()
    check_empty_results()
    report = audit_skill(ROOT)
    fixtures()
    check_names_and_partial_pages()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
