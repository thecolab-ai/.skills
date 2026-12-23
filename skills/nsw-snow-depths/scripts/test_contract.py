#!/usr/bin/env python3
"""Offline checks with a synthetic snow season."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "tests/fixtures/season.json").read_text())
NOW = datetime(2026, 12, 23, 10, 56, tzinfo=timezone.utc)


def invoke(code, *args, report=REPORT, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=report, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.side_effect = lambda zone: NOW.astimezone(zone)
        assert cli.main(["--json", "--year", "2020", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL if code == 2 else cli.URL + "?")
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0)
    assert data["meta"]["year_observations"] == 3 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2020-06-16"
    assert data["meta"]["courses_without_reports"] == ["Three Mile Dam"]
    early, zero, last = data["results"]
    assert early["depth_cm"] == 37.7 and early["quality"] == "G"
    assert zero["depth_cm"] == 0 and zero["course"] == "Deep Creek"
    assert invoke(0, "--course", "spencers creek")["results"] == [early, last]


def errors():
    invoke(2, "--course", "unknown")
    invoke(2, "--year", "1953")
    invoke(2, "--year", "2035")
    invoke(2, "--page", "2")
    invoke(6, "--course", "Three Mile Dam")
    invoke(6, report={})
    invoke(6, report={"2020": {"snowyhydro": {"level": []}}})
    for before, after in (("2020", "2019"), ("#text", "depth"), ("37.7", "NaN"),
                          ("G ", "Q"), ("2020-06-08T", "2020-07-08T"),
                          ("Deep Creek", "Spencers Creek"), ('"level":', '"next":2,"level":')):
        invoke(6, report=json.loads(json.dumps(REPORT).replace(before, after)))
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
