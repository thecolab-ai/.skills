#!/usr/bin/env python3
"""Offline council table and error contract."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(topic="lots", page=SAMPLE, failure=None, expected=0):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure) as fetch, redirect_stdout(output):
        code = cli.main([topic, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and fetch.call_count == int(expected != 2), data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"] and data["error"]["code"] == code
    return data


def checks():
    check_fixture()
    assert invoke("street")["meta"]["row_count"] == 8
    assert invoke()["meta"]["row_count"] == 13
    # The second rowspan must never inherit the first price.
    changed = SAMPLE.replace('rowspan="2">$2.40', 'rowspan="2">$3.60')
    rows = invoke(page=changed)["results"][1]["rows"]
    assert rows[2][2].startswith("$2.40") and rows[4][2].startswith("$3.60")
    invoke("missing", expected=2)
    for page in ("", "<html>unavailable</html>", SAMPLE[:-25], SAMPLE.replace("must register", "check"),
                 SAMPLE.replace("Saturday", "Friday", 1), SAMPLE.replace("Zone </th>", "Area </th>"),
                 SAMPLE.replace('rowspan="3"', 'rowspan="2"'), SAMPLE.replace('rowspan="2"', 'rowspan="3"'),
                 SAMPLE.replace("Minimum charge", ""), SAMPLE.replace("Height restrictions", "Limits"),
                 SAMPLE.replace("First 30 minutes", "First hour"), SAMPLE.replace("Zone D", "Zone C"),
                 SAMPLE.replace("</body>", '<a rel="next">More</a></body>')):
        invoke(page=page, expected=6)
    denied = cli.nzfetch.UnexpectedReply("HTTP 405")
    denied.status = 405
    assert "home connection" in invoke(failure=denied, expected=4)["error"]["message"]
    invoke(failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="70"), expected=4)
    assert limited["error"]["retry_after"] == "70"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("hours, bands, merged rows, conditions, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
