#!/usr/bin/env python3
"""Offline IRD parser and CLI contracts."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/uomi.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    assert data["meta"]["published"] == len(data["results"]) == 10
    assert data["meta"]["latest_data"] == "2026-07-08" and data["meta"]["warning"]
    for day, rate, credit in (("2020-05-08", "7.00%", "0.00%"),
                              ("2025-05-07", "10.88%", "4.30%"),
                              ("2025-05-08", "9.89%", "3.27%"),
                              ("2026-12-23", "8.97%", "2.25%")):
        selected = invoke("--on", day)
        row, = selected["results"]
        assert row["underpayment_charged"] == rate and row["overpayment_paid"] == credit
        assert ("warning" in selected["meta"]) == (day > "2026-07-08")
    for day in ("", "2019-08-28", "2026-12-24", "2025-02-29", "unknown"):
        invoke("--on", day, expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE + PAGE, PAGE[:-20], PAGE.replace("we pay", "we charge"),
                 PAGE.replace("8.97%", ""), PAGE.replace("3.27%", "3.27"),
                 PAGE.replace("8 May 2025", "16 January 2025"), PAGE.replace("2023", "2024"),
                 PAGE.replace("08 Jul 2026", "08 Jul 2024")):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
