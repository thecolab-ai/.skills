#!/usr/bin/env python3
"""Offline fare and error checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ISLAND, SAMPLE, check_fixture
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
    invoke("", 6, "days-bay")
    invoke(ISLAND, 6, "days-bay")
    invoke(ISLAND, 0, "somes")
    for old, new in (("2026", "2029"), ("15 May 2026", ""), ("10 Trip", "5 Trip"),
                     ("$12.00", "n/a"), ("<td>Adult</td>", ""), ("Supergold", "Other"),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'),
                     ("</html>", "<a class='next' href='?start=9'>&gt;</a></html>"),
                     ("</html>", '<script></script ><a rel="next" href="?page=2">2</a><script></script></html>')):
        assert old in SAMPLE
        invoke(SAMPLE.replace(old, new), 6, "days-bay")
    assert invoke(SAMPLE.replace("2026", "2024"), 0, "days-bay")["meta"]["latest_data"] == "2024-05-15"
    invoke(ISLAND.replace("$4", "$X"), 6, "somes")
    invoke(ISLAND.replace("Valid ID", ""), 6, "somes")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    invoke(refusal, 4, "somes")
    invoke(cli.nzfetch.Blocked("403"), 4, "somes")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "somes")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "somes")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
