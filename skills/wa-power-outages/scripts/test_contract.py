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
        clock.now.return_value = datetime.fromisoformat("2026-10-02T03:30:00+00:00")
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def fixtures():
    data = run(0)
    assert data["meta"]["visible_events"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-10-02T11:00:00+08:00"
    active, future = data["results"]
    assert active["flags"] == ["update_over_two_hours_old", "estimate_elapsed"]
    assert active["affected_customers"] == 20
    assert future["flags"] == ["restoration_time_unknown", "customers_unknown"]
    assert run(0, "--area", "example west")["results"] == [active]
    assert run(0, "--area", "Example East")["results"] == [active]
    run(2, "--area", "Example")
    run(2, "--area", "")
    for bad in ([], {}, [FEED[-1]], FEED + FEED[:1], [{"onMap": True}]):
        run(6, feed=bad)
    for change in ({"outageUpdatedTime": "20271101T000000+00:00"}, {"outageType": "NEW"},
                   {"areas": []}, {"affectedCustomers": -1}, {"startTime": None}, {"onMap": "true"}):
        run(6, feed=[{**FEED[0], **change}])
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture event visibility, times, coverage and network errors")
