#!/usr/bin/env python3
"""Offline store directory, branch and failure checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def check_fixtures():
    finder = (FIXTURES / "finder.html").read_text(encoding="utf-8")
    branch = (FIXTURES / "branch.html").read_text(encoding="utf-8")

    def run(command, query, responses, code=0, source_url=None):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=responses), redirect_stdout(out):
            actual = cli.main([command, query, "--json"])
        data = json.loads(out.getvalue())
        assert actual == code, data
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"]
        if source_url is not None:
            assert data["meta"]["source_url"] == source_url
        if code:
            assert data["results"] == [] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"]) == 1
        assert data["meta"]["source_url"].startswith(cli.BASE + "/")
        return data["results"][0]

    assert run("search", "Test", [finder])["name"] == "Four Square Tēst"
    assert run("search", "canterbury", [finder])["id"] == "test"
    with patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 21, tzinfo=cli.NZ)
        store = run("hours", "test", [finder, branch])
        assert "stale" in store["warning"]
    assert store["phone"] == "00 000 0000"
    assert store["hours"][0]["hours"] == "7:00am - 8:00pm"
    assert store["hours"][2] == {"label": "Christmas Day", "hours": "Closed"}
    link = '<a href="tel:000000000">00 000 0000</a>'
    unlisted = run("hours", "test", [finder, branch.replace(link, "")])
    assert unlisted["phone"] is None and unlisted["hours"] == store["hours"]
    run("hours", "test", [finder, branch.replace(link, link * 2)], 6)
    run("hours", "test", [finder, branch.replace("00 000 0000", "invalid")], 6)
    run("search", "", [], 2)
    run("search", "absent", [finder], 2)
    run("hours", "missing", [finder], 2)
    for bad in ["<html></html>", finder[:-10], finder.replace("Store details", "Other"),
                finder.replace("</div>", '</div><a rel="next">Next</a>'),
                finder.replace("/test", "/.."), finder.split("</div>")[0] + "</div></html>"]:
        run("search", "test", [bad], 6)
    for bad in [branch.replace("Tēst", "Different"), branch.replace("<td>", "<th>"),
                branch.replace("Closed", ""), branch.replace("Tuesday", "Monday"),
                branch.replace("1 Example", "2 Example"), branch.replace("</tr>", "", 1)]:
        run("hours", "test", [finder, bad], 6)
    christmas_first = (FIXTURES / "holiday-christmas-first.html").read_text(encoding="utf-8")
    new_year_first = (FIXTURES / "holiday-new-year-first.html").read_text(encoding="utf-8")
    store_url = cli.stores(finder)["test"]["url"]
    with patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 24, 0, 22, tzinfo=cli.NZ)
        for faulty in [christmas_first, new_year_first]:
            error = run("hours", "test", [finder, faulty], 6, source_url=store_url)
            assert "holiday hours table is inconsistent" in error["message"]
            malformed = faulty.replace("<td>Closed</td>", "<div>Closed</div>")
            error = run("hours", "test", [finder, malformed], 6)
            assert error["message"] == "Incomplete or inconsistent opening hours"
        clock.now.return_value = datetime(2025, 12, 25, tzinfo=cli.NZ)
        assert run("hours", "test", [finder, christmas_first])["hours"][0]["label"] == "Christmas Day"
    missing_today = branch.replace("<span>Today</span>", "")
    error = run("hours", "test", [finder, missing_today], 6)
    assert error["message"] == "Missing or misplaced Today marker"
    run("search", "test", [cli.nzfetch.Blocked("challenge")], 4)
    run("hours", "test", [finder, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="180")
    assert run("search", "test", [limited], 4)["retry_after"] == "180"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("directory_and_hours")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
