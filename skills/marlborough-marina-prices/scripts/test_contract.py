#!/usr/bin/env python3
"""Offline marina checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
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
    invoke(SAMPLE, 2, "northwest")
    invoke(SAMPLE, 6, "havelock")
    invoke("", 6, "picton")
    invoke(SAMPLE, 0, "picton")
    for old, new in (("Per day", "Per hour"), ("Per Month", "Per Week"), ("per metre", "per foot"),
                     ("$7,000.00", "$7,0.00"), ("$595.00", ""), ("<td>Permanent</td>", ""),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'),
                     ("</html>", "<!--><a rel='next' href='/more'>Next</a>--></html>"),
                     ("</html>", "<a class='next' href='/picton/2/'>2</a></html>")):
        assert old in SAMPLE
        invoke(SAMPLE.replace(old, new), 6, "picton")
    daily = cli.read_table("Casual Charges", "<th>Berthage</th><th>Per Day</th><th>Per Month</th>",
                           "<tr><td>12 metres</td><td>$50.00</td><td></td></tr>")
    assert daily[0]["prices_nzd"] == {"daily": 50, "monthly": None}
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    invoke(refusal, 4, "picton")
    invoke(cli.nzfetch.Blocked("403"), 4, "picton")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "picton")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "picton")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
