#!/usr/bin/env python3
"""Offline eBus parser and command checks."""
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
    args = ["--zones", "3"]
    data = invoke(SAMPLE, 0, *args)
    assert data["meta"]["zone_count"] == 3 and data["meta"]["paging_complete"]
    assert data["results"][6] == dict(payment="Bee Card", passenger="Community Services Card",
                                       zones=3, fare="$2.03")
    assert data["results"][7]["fare"] == "$3.03"
    invoke("", 2, "--zones", "4")
    invoke("", 2)
    invoke("", 6, *args)
    for old, new in (("3 Zones", "2 Zones"), ("Child 5 – 18", "Unknown"), ("$1.02", ""),
                     ('rowspan="4"', 'rowspan="2"'), ('rowspan="2"', ''), ("adult fare", ""),
                     ("Off peak only", ""), ("Zone 2 B", "Zone 1 A"), ("transfer ticket", "unlisted"),
                     ("</html>", ""), ("<td>Adult</td>", ""), ("<tr>", "<tr><td></td>"),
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
