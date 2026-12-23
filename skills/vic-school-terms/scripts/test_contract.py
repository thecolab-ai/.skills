#!/usr/bin/env python3
"""Offline calendar and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import exercise_fixtures

ROOT = Path(__file__).resolve().parents[1]


def invoke(year, code, **mock):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", **mock), redirect_stdout(out):
        assert cli.main([year, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(ROOT)
    exercise_fixtures()
    html = (ROOT / "tests/fixtures/calendar.html").read_text()
    assert invoke("2027", 0, return_value=html)["results"][1]["start"] == "2027-04-12"
    for year in ("2099", "unknown", "--unknown"):
        invoke(year, 2, return_value=html)
    for broken in ("", html[:180], html + html, html.replace("Start date", "Holiday"),
                   html.replace("Thursday 28", "Friday 28"), html.replace("Term 4", "Term 3"),
                   html.replace("students start", "pending"), html.replace("2026-", "2099-"),
                   html.replace("</table>", ""), html.replace("Friday 25 June", "Friday 5 March")):
        invoke("2027", 6, return_value=broken)
    invoke("2027", 5, side_effect=cli.nzfetch.FetchError("timeout"))
    invoke("2027", 4, side_effect=cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="90")
    assert invoke("2027", 4, side_effect=limited)["error"]["retry_after"] == "90"
    report["checks"].extend(["annual_calendar", "invalid_year", "schema_errors", "network_errors"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
