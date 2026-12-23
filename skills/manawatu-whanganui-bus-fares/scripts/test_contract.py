#!/usr/bin/env python3
"""Offline Connect parser and command checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    args = ["--zones", "4"]
    data = invoke(SAMPLE, 0, *args)
    assert data["meta"]["zones"] == 4 and data["meta"]["latest_data"] == "2026-05-04"
    assert data["results"][0]["values"]["Adult Bee Card"] == "$11.04"
    assert data["meta"]["total"] == 4 and data["meta"]["paging_complete"]
    invoke("", 2, "--zones", "5")
    invoke("", 2)
    invoke("", 6, *args)
    for old, new in (("4 Zone", "2 Zone"), ("Adult Cash", "Unknown"), ("$11.02", ""),
                     ("3 April 2025", "3 April 2027"), ("cap from 4 May", "cap from 5 May"),
                     ("*SuperGold", "*Other"), ("registered Bee Card", "cash"),
                     ("</html>", ""), ("<td>Free</td>", ""), ("<tr>", "<tr><td></td>"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        assert old in SAMPLE
        invoke(SAMPLE.replace(old, new, 1), 6, *args)
    invoke(cli.nzfetch.Blocked("403"), 4, *args)
    invoke(cli.nzfetch.FetchError("timeout"), 5, *args)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4, *args)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
