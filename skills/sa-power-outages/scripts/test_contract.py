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
        clock.now.return_value = datetime.fromisoformat("2026-12-23T11:11:00+00:00")
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def fixtures():
    data = run(0)
    assert data["meta"]["total_events"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-12-23T21:40:00+10:30"
    a, b = data["results"]
    assert a["estimate_elapsed"] and a["affected_customers"] == 22
    assert b["maintenance"] and b["estimated_restoration"] is None and b["affected_customers"] is None
    assert b["areas"] == [{"suburb": "Adelaide", "postcode": "5000"}]
    assert run(0, "--area", "example east")["results"] == [a]
    assert run(0, "--area", "5123")["results"] == [a]
    run(2, "--area", "Missing")
    run(2, "--area", "")
    rows = FEED["currentOutages"]
    for change in ({"currentOutages": []}, {"currentOutages": rows + rows}, {"next": "page2"},
                   {"lastUpdated": "2026-12-23T20:00:00"}, {"lastUpdated": "2026-12-23T23:00:00"},
                   {"searchCriteria": {"isEmpty": False}}, {"lastUpdated": "2026-10-04T02:25:00"}):
        run(6, feed={**FEED, **change})
    for change in ({"isPaw": 1}, {"affectedSuburbs": []}, {"affectedCustomers": -1},
                   {"startDateTime": None}, {"estimatedRestoration": "yesterday"}):
        run(6, feed={**FEED, "currentOutages": [{**rows[0], **change}]})
    assert cli.local_time("2026-05-01T13:00:00").isoformat().endswith("+09:30")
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
