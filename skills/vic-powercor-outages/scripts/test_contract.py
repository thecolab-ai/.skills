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
        clock.now.return_value = datetime.fromisoformat("2026-12-23T11:01:00+00:00")
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def fixtures():
    data = run(0)
    assert data["meta"]["total_orders"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-12-23T22:00:00+11:00"
    shared, single = data["results"]
    assert shared["customers"] == 13
    east, west = shared["areas"]
    assert east["estimate_elapsed"] and not west["estimate_elapsed"]
    assert west["estimated_restoration"] == "2026-12-24T00:30:00+11:00"
    assert single["areas"][0]["estimated_restoration"] is None
    assert run(0, "--area", "example west")["results"] == [shared]
    assert run(0, "--area", "3100")["results"] == [shared]
    run(2, "--area", "Example")
    run(2, "--area", "")
    base = FEED["ROWSET"]
    rows = base["ROW"]
    for bad in ([], {}, {**FEED, "next": "page2"}, {"ROWSET": {**base, "ROW": []}},
                {"ROWSET": {**base, "ROW": rows + rows[:1]}}):
        run(6, feed=bad)
    for stamp in ("2026-12-23T20:00:00", "2026-12-23T23:00:00"):
        run(6, feed={"ROWSET": {**base, "createDateTime": stamp}})
    for change in ({"ETR": "later"}, {"ETR": "02:30 05-04-2026"}, {"ETR": "02:30 04-10-2026"},
                   {"CUSTOMERS": "-1"}, {"TOWN": None}, {"BUSINESS": "Other"}, {"START_TIME": None}):
        run(6, feed={"ROWSET": {**base, "ROW": [{**rows[0], **change}]}})
    assert cli.local_time("09:00 01-07-2026").isoformat().endswith("+10:00")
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
