#!/usr/bin/env python3
"""Offline Centrepoint checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PRICES, SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE, 2, "unknown")
    invoke("", 6, "season")
    invoke(SAMPLE, 6, "season")
    invoke(SAMPLE, 0, "add-ons")
    for a, b in (("The Swing", ""), ("1 April", "5 April"), ("2027", "2025"),
                 ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'),
                 ("</html>", '<!--><a href="/more">Next</a><!-- --></html>'),
                 ("</html>", '<a href="/more"><span>Next</span></a></html>')):
        invoke(SAMPLE.replace(a, b), 6, "add-ons")
    for token in ("Senior", "Early Bird $44", "$47", "PRICING"):
        invoke(PRICES.replace(token, ""), 6, "prices")
    try:
        cli.parse(PRICES, "prices", datetime(2028, 1, 1, tzinfo=cli.nztime.NZ))
    except ValueError as exc:
        assert "ended" in str(exc)
    else:
        raise AssertionError("Expired prices")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4, "season")["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4, "season")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "season")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "season")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
