#!/usr/bin/env python3
"""Check WEM facility coverage, quantities and timing offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
HTML = (FIXTURES / "current.html").read_text()
START = datetime(2026, 12, 22, 8, tzinfo=cli.AWST)
INTERVAL_FIELD = "facilityScadaDispatchIntervals"


def sample():
    data = json.loads((FIXTURES / "scada.json").read_text())
    rows = data["data"][INTERVAL_FIELD]
    for code in ("ALBANY_WF1", "YANDIN_WF1"):
        rows.extend(dict(dispatchInterval=(START + timedelta(minutes=5*i)).isoformat(), code=code,
                         quantity=0) for i in range(3, 288))
    return data


def run(code, *args, html=HTML, data=None, error=None, hours=27):
    out = io.StringIO()
    reply = json.dumps(sample() if data is None else data)
    with patch.object(cli, "now", return_value=START + timedelta(hours=hours)), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[html, error or reply]) as fetch, redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == payload["meta"]["source_url"]
        assert payload["meta"]["complete"] and payload["meta"]["total"] == 2
    return payload


@patch.object(cli, "MIN_FACILITIES", 2)
def fixtures():
    p = run(0)
    assert p["meta"]["latest_data"] == "2026-12-23T07:55:00+08:00"
    assert p["meta"]["intervals"] == 288 and len(p["results"]) == 2
    assert p["results"][0]["signed_mwh"] == "1.970444648"
    early = run(0, "--facility", "yandin_wf1", "--start", "08:05")
    assert early["results"] == [dict(facility="YANDIN_WF1", signed_mwh="15.0089178")]
    negative = sample()
    negative["data"][INTERVAL_FIELD][-1]["quantity"] = -2.35
    late = run(0, "--start", "07:55", data=negative)
    assert late["meta"]["first_start"] == "2026-12-23T07:55:00+08:00"
    assert late["results"][1]["signed_mwh"] == "-2.35"
    run(2, "--start", "07:57")
    run(2, "--facility", "missing")
    run(6, hours=23)
    assert "30 hours" in run(0, "--start", "08:00", hours=54)["meta"]["warning"]
    assert "30 hours" not in early["meta"]["warning"]
    for listing in ("", HTML[:-12], HTML.replace("SCADA_", "NEW_"), '<a href="?page=2">' + HTML,
                    "<link rel='next' href='?page=2'>" + HTML):
        run(6, html=listing)
    for bad in (None, True, "4", float("nan")):
        data = sample()
        data["data"][INTERVAL_FIELD][0]["quantity"] = bad
        run(6, data=data)
    rows = sample()["data"][INTERVAL_FIELD]
    for bad in ([], rows[:-1], rows + rows[:1], rows[:1] + rows[:-1],
                [r for r in rows if r["code"] == "YANDIN_WF1"]):
        data = sample()
        data["data"][INTERVAL_FIELD] = bad
        run(6, "--facility", "YANDIN_WF1", data=data)
    run(6, data={})
    run(6, data=dict(sample(), warnings=["partial"]))
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture WEM quantities, intervals, facility coverage and errors")
