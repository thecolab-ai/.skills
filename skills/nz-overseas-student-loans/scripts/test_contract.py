#!/usr/bin/env python3
"""Check the overseas repayment table without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/repayments.html").read_text(encoding="utf-8")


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
    meta = data["meta"]
    assert meta["latest_data"] == "2026-05-05" and meta["currency"] == "NZD"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 6
    assert "will not go down" in meta["conditions"][-1]
    rows = data["results"]
    assert rows[0]["by_30_september"] == "Half your total loan balance."
    assert "remaining half" in rows[0]["total_by_31_march"]
    assert rows[2] == dict(loan_balance="$15,000 to $30,000", by_30_september="$1,000", total_by_31_march="$2,000")
    assert rows[-1]["loan_balance"] == "over $60,000" and rows[-1]["total_by_31_march"] == "$5,000"
    invoke("--balance", "15000", expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2024"), PAGE.replace("2026", "2027"),
                 PAGE.replace("Total amount", "Extra amount"), PAGE.replace("will not go down", "will go down"),
                 PAGE.replace("over $60,000", "over $70,000"), PAGE.replace("$500", ""),
                 PAGE.replace("$15,000 to", "$16,000 to"), PAGE.replace("</table>", ""),
                 PAGE.replace("Half your", "All your"), PAGE.replace("<h4>", "<h5>"),
                 PAGE.replace("</tbody>", "<tr></tr></tbody>"), PAGE + '<a rel="next">Next</a>'):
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
