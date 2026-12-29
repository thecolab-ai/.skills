#!/usr/bin/env python3
"""Offline Newcastle notifications, time and feed coverage checks."""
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
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
COUNT = {"count": 2}

FIXTURES = ROOT / "tests/fixtures"
EMPTY = json.loads((FIXTURES / "empty.json").read_text())
ZERO = json.loads((FIXTURES / "empty-count.json").read_text())


def run(*args, code=0, responses=None, now=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_json", side_effect=responses or [COUNT, PAGE]):
        clock.now.return_value = now or datetime(2026, 12, 23, 16, 50, 39, tzinfo=timezone.utc)
        clock.min = datetime.min
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    data = run()
    page = json.loads(json.dumps(PAGE))
    old, recent = [f["attributes"] for f in page["features"]]
    recent.update(affected_land="Lot 1 DP 123, Lot 2 DP 123", application_desc="Café – owner’s works")
    match = run("--number", "DA–2026/00006", "--address", "Example Street, Test Suburb",
                "--proposal", "cafe owner's", responses=[COUNT, page])
    assert run("--address", "Example St., Test Suburb")["meta"]["returned"] == 2
    road = json.loads(json.dumps(PAGE))
    road["features"][0]["attributes"]["primary_prop_address"] = "30 Example Road  Test Suburb NSW 2300"
    for term in ("30 Exāmple Rd.", "30 Example Rd, Test Suburb", "30 Example Road"):
        assert run("--address", term, responses=[COUNT, road])["results"][0]["number"] == "DA2026/00000"
    assert len(match["results"]) == 1
    assert match["results"][0]["affected_land"] == recent["affected_land"]
    assert run("--number", "DA 2026/00006")["results"][0]["affected_land"] is None
    assert run("--number", "‘DA 2026/00006’")["meta"]["returned"] == 1
    run("--number", "DA2026/00’006", code=2)
    run("--proposal", "’", code=2)
    run("--address", ",.", code=2)
    run("--proposal", "cafe", code=6, responses=[COUNT, {"features": [None, PAGE["features"][0]]}])
    with patch.object(cli, "fetch_json", side_effect=[COUNT, page]) as fetch, \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=timezone.utc)
        clock.min = datetime.min
        assert cli.main(["--proposal", "café"]) == 0
        assert recent["affected_land"] in out.getvalue() and old["application_file_id"] not in out.getvalue()
        assert "affected_land" in fetch.call_args.args[0]
    assert data["meta"]["stale_returned"] == 1 and data["meta"]["paging_complete"]
    assert data["meta"]["today_sydney"] == "2026-12-24"
    assert not data["meta"]["partial"] and data["meta"]["skipped_count"] == 0
    old, recent = data["results"]
    assert old["synced_at"] == "2026-05-29T03:45:31+00:00"  # AEST
    assert recent["synced_at"] == data["meta"]["latest_data"] == "2026-12-23T16:50:00+00:00"  # AEDT
    assert old["ended_before_today"] and old["stale"] and not recent["stale"]
    assert recent["start"] == "2026-12-09" and recent["finish"] == "2027-01-14"
    assert run("--address", "street test", "--on", "today")["results"] == [recent]
    assert run("--number", "da2026/00000", "--on", old["finish"])["results"] == [old]
    assert run("--on", recent["start"])["results"] == [recent]


def hostile():
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli, "fetch_json", side_effect=[ZERO, EMPTY]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No exhibitions listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for args in [("--address", " "), ("--address", "unknown"), ("--number", "unknown"),
                 ("--on", "2026-06-10"), ("--on", "2026-02-29"), ("--bad",)]:
        run(*args, code=2)
    run(now=datetime(2026, 12, 26, 16, 50, tzinfo=timezone.utc))
    old = run(now=datetime(2026, 12, 26, 16, 50, 1, tzinfo=timezone.utc))
    assert old["results"] and "no sync" in old["meta"]["warning"]
    run("--address", "’", code=2, responses=[])
    partial = run(now=datetime(2026, 12, 20, tzinfo=timezone.utc))
    assert partial["meta"]["stale_returned"] == partial["meta"]["skipped_count"] == 1
    run(code=6, responses=[ZERO, PAGE])
    run(code=6, responses=[ZERO, {"features": []}])
    run(code=6, responses=[ZERO, dict(EMPTY, nextPage=2)])
    run(code=6, responses=[dict(ZERO, nextPage=2), EMPTY])
    run(code=6, responses=[{"count": 3}, PAGE])
    run(code=6, responses=[COUNT, dict(PAGE, exceededTransferLimit=True)])
    run(code=6, responses=[COUNT, {"features": PAGE["features"][:1] * 2}])
    for key, value in [("sync_date", None), ("notification_finish_date", 1),
                       ("notification_start_date", 1799884800000), ("application_desc", " "),
                       ("on_notification_calc", "No")]:
        page = json.loads(json.dumps(PAGE))
        page["features"][0]["attributes"][key] = value
        partial = run(responses=[COUNT, page])
        run("--address", "unknown", code=6, responses=[COUNT, page])
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"] == ["OBJECTID 44354"]
        assert [row["number"] for row in partial["results"]] == ["DA2026/00006"]
    run(code=6, responses=[COUNT, json.loads(json.dumps(PAGE).replace("sync_date", "modified"))])
    run(code=4, responses=[{"error": {"code": 403}}])
    run(code=5, responses=[cli.nzfetch.FetchError("unavailable")])
    error = run(code=4, responses=[COUNT, cli.nzfetch.RateLimited("429", retry_after="60")])
    assert error["error"]["retry_after"] == "60"


def check_redirects():
    layer = cli.SOURCE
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


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
