#!/usr/bin/env python3
"""Offline parking rate and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, check_fixture
from contract_test import audit_skill


def invoke(airport, page, code):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out):
        assert cli.main([airport, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke("unknown", "", 2)
    for airport, sample in SAMPLES.items():
        invoke(airport, sample, 0)
        invoke(airport, "", 6)
        for old, new in (("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'),
                         ("</html>", "<!--><a rel='next' href='/more'>Next</a>--></html>"),
                         ("</html>", '<a href="/more"><span>Next</span></a></html>'),
                         ("</h2>", "</h2>Effective 2015"), ("Free", ""), ("Free", "$0"),
                         ("<tr>", "<tr><td>More</td>"), ("<td>", '<td colspan="2">')):
            invoke(airport, sample.replace(old, new, 1), 6)
    for airport, old, new in [
        ("nelson", "Long Stay Parking", "Main Parking"), ("nelson", "no hourly", "an hourly"),
        ("nelson", "Day 5", "Day 4"), ("marlborough", "Short-term", "Long-term"),
        ("marlborough", "<td>$16</td>", ""), ("marlborough", "weekly", "monthly"),
    ]:
        assert old in SAMPLES[airport]
        invoke(airport, SAMPLES[airport].replace(old, new, 1), 6)
    invoke("nelson", cli.nzfetch.Blocked("403"), 4)
    invoke("nelson", cli.nzfetch.FetchError("timeout"), 5)
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke("marlborough", refusal, 4)["error"]["message"]
    invoke("marlborough", cli.nzfetch.UnexpectedReply("HTTP 404"), 6)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke("nelson", limited, 4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
