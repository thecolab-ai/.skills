#!/usr/bin/env python3
"""Check both deposit table formats without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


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
    data = invoke("savings")
    assert data["meta"]["latest_data"] == "2026-12-23"
    assert len(data["results"]) == 6 and data["results"][0]["rate"] == "1.23% p.a."
    data = invoke("terms")
    assert data["meta"]["total"] == len(data["results"]) == 14
    assert "$4,567" in data["meta"]["deposit_limits_nzd"]
    assert data["results"][0]["term_pie_available"] == "No"
    assert data["results"][-1]["term_pie_available"] == "Yes"
    assert data["results"][-1]["rate"] == "1.13% p.a."
    invoke("unknown", expected=2)
    invoke("savings", "--page", "2", expected=2)
    for page in ("", PAGE[:-11], PAGE + PAGE, PAGE.replace("2026", "2024"),
                 PAGE.replace("2026", "2027"), PAGE.replace("Digital Saver", "Cash PIE"),
                 PAGE.replace("1.23% p.a.", ""), PAGE.replace("monthly", "quarterly")):
        invoke("savings", page=page, expected=6)
    for old in ("Term PIE available?", "5 years", "1.13%", "on maturity", "Minimum", "Yes", "*Term PIE"):
        invoke("terms", page=PAGE.replace(old, ""), expected=6)
    invoke("terms", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("terms", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("savings", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
