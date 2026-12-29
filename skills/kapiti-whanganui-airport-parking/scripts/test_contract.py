#!/usr/bin/env python3
"""Offline airport rate checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import KAPITI, SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE, 2, "unknown")
    invoke("", 6, "kapiti")
    invoke(SAMPLE, 6, "kapiti")
    assert invoke(SAMPLE, 0, "whanganui")["meta"]["latest_data"] is None
    assert "Undated" in invoke(KAPITI, 0, "kapiti")["meta"]["warning"]
    for a, b in (("after the last", "before the last"), ("$18", ""), ("24 hour", "12 hour"),
                 ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'),
                 ("</html>", "<a rel='next' href='?p=2'>More</a></html>")):
        invoke(SAMPLE.replace(a, b), 6, "whanganui")
    for a, b in (("Sunday", "Saturday"), ("7:00am", "29:95am"), ("$10", "POA"),
                 ("Coins", "Cash"), ("prior arrangement", "payment"), ("$2", "$2 plus $1")):
        invoke(KAPITI.replace(a, b), 6, "kapiti")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4, "kapiti")["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4, "kapiti")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "kapiti")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "kapiti")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
