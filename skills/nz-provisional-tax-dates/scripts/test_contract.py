#!/usr/bin/env python3
"""Check the provisional tax tables without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/dates.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    assert data["meta"]["latest_data"] == "2026-11-26" and data["meta"]["balance_date"] == "31 March"
    assert [len(r["instalments"]) for r in data["results"]] == [6, 3, 12, 6]
    for schedule, first in [("ratio", "28 June"), ("standard-estimation", "28 August"),
                            ("aim-monthly", "28 May"), ("aim-two-monthly", "28 June")]:
        row, = invoke("--schedule", schedule)["results"]
        assert row["schedule"] == schedule and row["instalments"][0]["due_date"] == first
        assert row["instalments"][-1]["due_date"] == "7 May"
    monthly = data["results"][2]["instalments"]
    assert [item["due_date"] for item in monthly[7:9]] == ["15 January", "28 January"]
    invoke("--schedule", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2024"),
                 PAGE.replace("2026", "2027"), PAGE.replace("Due date", "Amount"),
                 PAGE.replace("28 June", "31 June"), PAGE.replace(">1</td>", ">2</td>"),
                 PAGE.replace("31 March", "30 June"), PAGE.replace("2 or 6-monthly", "monthly"),
                 PAGE.replace("file monthly GST returns", "file quarterly GST returns")):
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
