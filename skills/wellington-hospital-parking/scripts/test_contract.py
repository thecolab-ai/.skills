#!/usr/bin/env python3
"""Offline visitor parking checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import WELLINGTON, KENEPURU, SAMPLE, check_fixture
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
    invoke("", 6, "hutt")
    invoke(SAMPLE, 0, "hutt")
    invoke(SAMPLE, 6, "wellington")
    for a, b in (("continuous hours", ""), ("$25", ""), ("Parking fees", "Fees"),
                 ("</p>", ""), ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        invoke(SAMPLE.replace(a, b), 6, "hutt")
    invoke(WELLINGTON.replace("weekends", "holidays"), 6, "wellington")
    invoke(WELLINGTON.replace("<li>Mein Street</li>", ""), 6, "wellington")
    invoke(KENEPURU.replace("free.", "free for 5 minutes."), 6, "kenepuru")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4, "wellington")["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4, "wellington")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "wellington")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "wellington")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
