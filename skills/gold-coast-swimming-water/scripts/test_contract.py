#!/usr/bin/env python3
"""Offline checks with synthetic council readings."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "tests/fixtures/report.json").read_text())
NOW = datetime(2026, 12, 23, 10, 56, tzinfo=timezone.utc)


def invoke(code, *args, report=REPORT, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=report, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0)
    assert data["meta"]["source_records"] == 3 and data["meta"]["reporting_sites"] == 2
    assert data["meta"]["latest_data"] == "2026-12-23T17:00:00+10:00"
    pool, beach = data["results"]
    assert pool["prediction"] == "Forecast unavailable" and pool["enterococci_cfu_per_100ml"] == 0
    assert beach["sampled_at"] == "2026-12-19T10:11:12+10:00" and beach["sample_grade"] == "Good"
    assert beach["prediction"] == "Pollution possible" and not beach["prediction_stale"]
    assert invoke(0, "--site", "TEST BEACH")["results"] == [beach]
    old = change("23-Dec", "22-Dec")
    old = json.loads(json.dumps(old).replace("19/12", "01/12"))
    stale = invoke(0, report=old)["results"][1]
    assert stale["prediction_stale"] and stale["prediction"] is None and stale["sample_older_than_18_days"]


def change(before, after):
    return json.loads(json.dumps(REPORT).replace(before, after))


def errors():
    invoke(2, "--site", "unknown")
    invoke(2, "--page", "2")
    for broken in ({}, dict(REPORT, data=[]), dict(REPORT, totalRows=4), dict(REPORT, warnings=["alert"]),
                   change("23-Dec", "24-Dec"), change("19/12", "24/12"), change("CFU/100mL", "CFU/L"),
                   change("13:00", "17:00"), change("Pollution possible", "unrecognised"),
                   change('"operator": "="', '"operator": "<"'), change('"valid": true', '"valid": false'),
                   change('"displayValue": "4"', '"displayValue": ""')):
        invoke(6, report=broken)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
