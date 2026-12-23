#!/usr/bin/env python3
"""Offline checks for Metro notice retrieval."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


def invoke(*args, expected=0, page=None, failure=None):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(output):
        code = cli.main(["updates", *args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_board():
    smoke_test.check_fixture()
    page = smoke_test.SAMPLE.read_text()
    assert invoke(page=page)["meta"]["matched"] == 2
    for route in ["84", "85", "rol"]:
        data = invoke("--route", route, page=page)
        assert data["meta"]["matched"] == 1 and data["results"][0]["route"] == "ROL"
        assert any("blank" in w for w in data["meta"]["warnings"])
    for route in ["Orbiter", "or"]:
        assert invoke("--route", route, page=page)["results"][0]["route"] == "Or"
    for route in ["", "8", "missing"]:
        invoke("--route", route, page=page, expected=2)
    for broken in ("", "<main>Maintenance</main>", page.split("</main>")[0],
                   page.replace("Starts", "Ends"), page.replace("04 May", "31 April"),
                   page.replace("10 May", "01 May"), page.replace("routeOr", "other", 1),
                   page.replace("row-item", "other", 1), page.replace("updates_1", "updates_2"),
                   page.replace("</main>", '<a rel="next">Next</a></main>')):
        invoke(page=broken, expected=6)
    invoke(failure=cli.nzfetch.Blocked("HTTP 403"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), expected=4)
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_board()
        report["checks"].append("Metro route coverage, dates, partial boards, errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
