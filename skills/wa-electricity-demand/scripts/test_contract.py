#!/usr/bin/env python3
"""Check both AEMO formats offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/readings.json").read_text())
NOW = datetime(2026, 12, 23, 20, 35, tzinfo=cli.AWST)
DAY = ["--day", "2026-12-21"]


def report(rows):
    return json.dumps(dict(data=dict(data=rows), errors=[], warnings=[], infos=[]))


LIVE = report(SAMPLE["estimate"])


def run(code, *args, data=LIVE, now=NOW, error=None):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()[:300]
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
        if code == 2:
            fetch.assert_not_called()
    else:
        assert payload["meta"]["source_url"] == fetch.call_args.args[0]
    return payload


def fixtures():
    live = run(0)
    assert live["meta"]["latest_data"] == SAMPLE["estimate"]["asAtTimeStamp"]
    assert live["results"][0]["operational_withdrawal_mw"] == -7.873
    start = datetime.fromisoformat(SAMPLE["interval"]["dispatchInterval"])
    rows = [dict(SAMPLE["interval"], dispatchInterval=(start+timedelta(minutes=5*i)).isoformat(),
                 asAtTimeStamp=(start+timedelta(minutes=5*(i+1))).isoformat()) for i in range(288)]
    assert len(run(0, *DAY, data=report(rows))["results"]) == 288
    last = run(0, *DAY, "--start", "07:55", data=report(rows))
    assert last["meta"]["returned"] == 1 and last["meta"]["total"] == 288
    assert last["results"][0]["start"] == "2026-12-22T07:55:00+08:00"
    assert last["results"][0]["operational_demand_mw"] == 1977.75867
    for args in (["--day", "2026-12-23"], ["--day", "bad"], ["--start", "07:55"], DAY + ["--start", "08:01"]):
        run(2, *args)
    for bad in (rows[:-1], rows[:1] + rows[:-1], [], None):
        run(6, *DAY, data=report(bad))
    assert "three minutes" in run(0, now=NOW + timedelta(minutes=3))["meta"]["kind"]
    run(6, now=NOW - timedelta(minutes=1))
    for bad in ("", LIVE[:-5], LIVE.replace("operationalDemandEstimate", "demand"),
                LIVE.replace("-7.873", "NaN"), LIVE.replace("2866.6606", "false"),
                LIVE.replace("+08:", "+10:"), LIVE.replace("[]", '["warning"]')):
        run(6, data=bad)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    for failure in (cli.nzfetch.UnexpectedReply, cli.nzfetch.FetchError):
        missing = failure("HTTP 404")
        missing.status = 404
        error = run(5, *DAY, error=missing)["error"]
        assert error["type"] == "upstream_unavailable" and "daily files can lag" in error["message"]
    live_missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    live_missing.status = 404
    run(6, error=live_missing)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture timestamps, signed MW, historical coverage and errors")
