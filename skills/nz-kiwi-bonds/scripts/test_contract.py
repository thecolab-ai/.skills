#!/usr/bin/env python3
"""Offline Kiwi Bond table, dates and CLI contracts."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "rates.html").read_text(encoding="utf-8")
NOTICE = (FIX / "notice.html").read_text(encoding="utf-8")


def invoke(*args, page=PAGE, notice=NOTICE, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page, notice]):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    assert data["meta"]["latest_data"] == "2026-11-06"
    assert data["meta"]["notice"]["latest_data"] == "2026-08-25"
    assert data["meta"]["notice"]["retrieved_at"].endswith("Z")
    assert [r["percent_per_annum"] for r in data["results"]] == ["3.00", "3.25", "3.50", "3.75"]
    assert data["results"][1]["maturity"] == "1 year"
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("Maturity", "Name"),
                 PAGE.replace("4 years", "2 years"), PAGE.replace("3.00", "3.01"),
                 PAGE.replace("per annum", "per month"), PAGE.replace("2026", "2024"),
                 PAGE.replace("/investor-resources", "https://example.invalid")):
        invoke(page=page, expected=6)
    for notice in ("", NOTICE[:-22], NOTICE.replace("effective from", "issued on"),
                   NOTICE.replace("25 August", "25 December"), NOTICE.replace("3.50", "0")):
        invoke(notice=notice, expected=6)
    invoke("--page", "2", expected=2)
    invoke("--term", "unknown", expected=2)
    invoke(page=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(notice=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(notice=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
