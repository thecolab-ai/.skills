#!/usr/bin/env python3
"""Offline fare, eligibility note and completeness checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import checks, fixture
from contract_test import audit_skill


def invoke(service, page, code=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        assert cli.main([service, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert not data["results"] and data["error"]["code"] == code
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"])
        assert data["meta"]["latest_data"] is None and data["meta"]["currency"] == "NZD"
    assert fetch.call_count == (service in cli.SERVICES)
    return data


def hostile():
    checks()
    for service in cli.SERVICES:
        page = fixture(service)
        invoke(service, page)
        for old, new in (("</html>", ""), ("</html>", "<a class='next' href='/fares/2'>2</a></html>"), ("<td>", "<td rowspan='2'>"), ("$", ""), ("<main>", "<main>2027"),
                         ("</main>", '<a rel="next">Next</a></main>'), ("<th>", "<td>")):
            invoke(service, page.replace(old, new, 1), 6)
    page = fixture("temuka")
    assert "under 18" in invoke("temuka", page)["meta"]["warning"]
    for old, new in (("N/A", ""), ("SuperGold", "new"), ("Adult", "Unknown"),
                     ("Metrocard</th><th>Cash", "Cash</th><th>Metrocard")):
        invoke("temuka", page.replace(old, new), 6)
    invoke("school", page, 6)
    invoke("myway", "", 6)
    invoke("urban", None, 2)
    invoke("school", cli.nzfetch.Blocked("403"), 4)
    invoke("school", cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke("myway", limited, 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        hostile()
        report["checks"].extend(["payment columns", "conditions", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
