#!/usr/bin/env python3
"""Offline store directory, branch and failure checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def check_fixtures():
    finder = (FIXTURES / "finder.html").read_text(encoding="utf-8")
    branch = (FIXTURES / "branch.html").read_text(encoding="utf-8")

    def run(command, query, responses, code=0):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=responses), redirect_stdout(out):
            actual = cli.main([command, query, "--json"])
        data = json.loads(out.getvalue())
        assert actual == code, data
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"]
        if code:
            assert data["results"] == [] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"]) == 1
        assert data["meta"]["source_url"].startswith(cli.BASE + "/")
        return data["results"][0]

    assert run("search", "Test", [finder])["name"] == "Four Square Tēst"
    assert run("search", "canterbury", [finder])["id"] == "test"
    with patch.object(cli, "datetime") as clock:
        clock.now.return_value.weekday.return_value = 0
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
