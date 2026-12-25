#!/usr/bin/env python3
"""Compare synthetic schedule and API responses offline."""
import copy
from datetime import datetime
import html
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=cli.AWST)


def check_schedule():
    def run(*args, feed=SAMPLE, mismatch=False, now=NOW, fault=None, extra=""):
        props = {"selectedPort": "", "dataUrl": "/api/shipping-schedule",
                 "vessels": (SAMPLE if mismatch else feed)["vessels"]}
        body = f'<html><div inject-react="ShippingSchedule" data-props="{html.escape(json.dumps(props))}"></div>{extra}</html>'
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
                cli.nzfetch, "fetch_text", return_value=body), patch.object(
                cli.nzfetch, "fetch_json", return_value=feed, side_effect=fault):
            clock.now.return_value = now
            return cli.run([*args, "--json"])

    data = run("--vessel", "example a")
    assert [r["port"] for r in data["results"]] == ["Albany", "Esperance"]
    assert data["meta"]["latest_data"] == "2026-12-21"
    assert data["results"][0]["eta"] != data["results"][0]["berthing"]
    row, = run("--port", "bunbury", "--status", "at-anchor")["results"]
    assert row["commodities"] == [] and row["berth"] is None
    for args in (("--vessel", "absent"), ("--port", "perth"), ("--status", "unexpected"),
                 ("--port", "bunbury", "--status", "due"), ("--page", "2"), ("--page", "0")):
        assert run(*args)["error"]["code"] == 2
    many = copy.deepcopy(SAMPLE)
    many["vessels"].extend(dict(SAMPLE["vessels"][0], vesselId=100 + i) for i in range(23))
    assert run(feed=many)["meta"]["next_page"] == 2
    end = run("--page", "2", feed=many)
    assert end["meta"]["paging_finished"] and end["results"][0]["vessel_id"] == 122
    assert run(feed=many, mismatch=True)["error"]["code"] == 6
    # An empty feed and widget display no notice, so they never read as an empty port.
    for args in ((), ("--port", "albany"), ("--page", "2")):
        empty = run(*args, feed=dict(SAMPLE, vessels=[]))
        assert empty["error"]["code"] == 6 and empty["results"] == []
    failed = run(feed=dict(SAMPLE, error="Schedule source timed out"))
    assert failed["error"]["code"] == 6
    for extra in ("<a class='next' href='?page=2'>2</a>", "<p>Schedule unavailable</p>", "<table><tr>"):
        assert run(feed=dict(SAMPLE, vessels=[]), extra=extra)["error"]["code"] == 6
    assert run(extra="<a class='next' href='?page=2'>2</a>")["error"]["code"] == 6
    one = run(feed=dict(SAMPLE, vessels=SAMPLE["vessels"][:1]))
    assert len(one["results"]) == 1 and one["meta"]["latest_departed_etd"] is None
    for changes in ({"next": 2},
                    {"vessels": SAMPLE["vessels"] * 2}):
        assert run(feed=dict(SAMPLE, **changes))["error"]["code"] == 6
    for changes in ({"status": "other"}, {"etd": "bad"}, {"eta": "2026-12-28T00:00:00"},
                    {"portId": "bunbury"}, {"commodities": "none"}):
        bad = copy.deepcopy(SAMPLE)
        bad["vessels"][0].update(changes)
        assert run(feed=bad)["error"]["code"] == 6
    del bad["vessels"][0]["vesselName"]
    assert run(feed=bad)["error"]["code"] == 6
    assert "seven days old" in run(now=datetime(2027, 1, 3, tzinfo=cli.AWST))["meta"]["note"]
    assert run(fault=cli.nzfetch.FetchError("reset"))["error"]["code"] == 5
    assert run(fault=cli.nzfetch.Blocked("challenge"))["error"]["code"] == 4
    limited = run(fault=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert limited["error"]["code"] == 4 and limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    from contract_test import run_contract_test
    check_schedule()
    raise SystemExit(run_contract_test(ROOT))
