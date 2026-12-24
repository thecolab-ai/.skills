#!/usr/bin/env python3
"""Check visible map events, ageing and errors offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FEED = json.loads((ROOT / "tests/fixtures/events.json").read_text())


def run(code, *args, feed=FEED, error=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", return_value=feed, side_effect=error):
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:31:00+00:00")
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def fixtures():
    data = run(0)
    assert data["meta"]["total_groups"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-12-23T09:30:00+00:00"
    a, b = data["results"]
    assert a["restored_at"] is None and a["impacted_customers"] == 23
    assert b["restored_at"] == "2026-12-23T17:15:00" and b["impacted_customers"] == 12
    assert "Latitude" not in str(data) and "test1" not in str(data)
    assert run(0, "--area", "example")["results"] == [a]
    assert run(0, "--area", "3002")["results"] == [b]
    run(2, "--area", "Missing")
    run(2, "--area", "")
    for bad in ([], FEED + FEED, {}, [{"EventId": "x"}]):
        run(6, feed=bad)
    event = FEED[0]
    planned = dict(event, Type="Planned", EstimatedRestorationTime=None,
                   PlannedEndTime="2026-12-23T23:59:00", History=[])
    # A local update after two groups stamped in UTC, including fractions.
    utc = dict(event, LastUpdatedTime="2026-12-23T09:20:22.400Z")
    local = dict(planned, EventId="other", LastUpdatedTime="2026-12-23T20:27:32")
    mixed = run(0, feed=[local, utc])
    assert mixed["meta"]["latest_data"] == "2026-12-23T09:27:32+00:00"
    assert not mixed["meta"]["partial"] and mixed["meta"]["returned"] == 3
    assert mixed["results"][-1]["event_updated_at"] == "2026-12-23T09:20:22.400000+00:00"
    offset = dict(local, LastUpdatedTime="2026-12-23T20:27:32+11:00")
    assert run(0, feed=[utc, offset])["meta"]["latest_data"] == mixed["meta"]["latest_data"]
    assert cli.update_time("2026-05-01T10:00:00").isoformat() == "2026-05-01T00:00:00+00:00"
    for stamp in ("2026-12-23T20:27:32+10:60", "2026-12-23T20:31:01", "2026-04-05T02:05:00",
                  "2026-10-04T02:25:00", "2026-12-23", "bad"):
        invalid = dict(local, LastUpdatedTime=stamp)
        run(6, feed=[invalid])
        kept = run(0, feed=[utc, invalid])
        assert kept["meta"]["partial"] and kept["meta"]["skipped_count"] == 1
        assert kept["meta"]["skipped"][0]["position"] == 2 and kept["meta"]["returned"] == 2
        assert kept["meta"]["latest_data"] == "2026-12-23T09:20:22.400000+00:00"
    group = run(0, feed=[planned])["results"][0]
    assert group["estimated_restoration"] == planned["PlannedEndTime"], group
    assert group["estimate_source"] == "PlannedEndTime" and not group["estimate_elapsed"]
    assert a["estimate_source"] == "EstimatedRestorationTime" and b["estimate_source"] is None
    explicit = dict(planned, EstimatedRestorationTime="2026-12-23T19:30:00")
    chosen = run(0, feed=[explicit])["results"][0]
    assert chosen["estimated_restoration"] == explicit["EstimatedRestorationTime"] and chosen["estimate_elapsed"]
    assert run(0, feed=[dict(planned, PlannedEndTime=None)])["results"][0]["estimate_source"] is None
    run(6, feed=[dict(planned, PlannedEndTime="later")])
    run(6, feed=[dict(planned, PlannedEndTime="2026-10-04T02:25:00")])
    for change in ({"Status": "Cancelled"}, {"ImpactedCustomers": 1}, {"Location": None},
                   {"RestorationTime": "2026-12-22T13:00:00", "StartTime": "2026-12-22T09:00:00"}):
        hidden = {**event, "EventId": "hidden", "History": [], **change}
        assert run(0, feed=FEED + [hidden])["results"] == [a, b]
    old = run(0, feed=[dict(event, LastUpdatedTime="2026-12-23T08:00:00Z")])
    assert "Stale" in old["meta"]["notice"] and old["meta"]["returned"] == 2
    run(6, feed=[dict(event, History={})])
    for change in ({"ImpactedSuburbs": []}, {"ImpactedCustomers": -1}, {"EstimatedRestorationTime": "unknown"}):
        run(6, feed=[{**event, **change, "History": []}])
        partial = run(0, feed=[{**event, **change}])
        assert partial["meta"]["partial"] and partial["results"] == [b]
        assert partial["meta"]["skipped"][0]["group"] == 0
    assert cli.local_time("2026-05-01T13:00:00").isoformat().endswith("+10:00")
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture event visibility, times, coverage and network errors")
