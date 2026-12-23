#!/usr/bin/env python3
"""Offline store directory, branch and failure checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def check_fixtures():
    finder = (FIXTURES / "finder.html").read_text(encoding="utf-8")
    branch = (FIXTURES / "branch.html").read_text(encoding="utf-8")

    def run(command, query, responses, code=0, source_url=None, date=(2026, 12, 23)):
        out = io.StringIO()
        with (
            patch.object(cli.nzfetch, "fetch_text", side_effect=responses),
            patch.object(cli, "datetime", wraps=datetime) as clock,
            redirect_stdout(out),
        ):
            clock.now.return_value = datetime(*date, tzinfo=cli.NZ)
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
    store = run("hours", "test", [finder, branch])
    assert "Undated schedule" in store["warning"]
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
    store_url = cli.stores(finder)["test"]["url"]

    def refuse(table, date):
        error = run("hours", "test", [finder, table], 6, source_url=store_url, date=date)
        assert "holiday hours table is inconsistent" in error["message"]

    christmas_first = (FIXTURES / "holiday-christmas-first.html").read_text(encoding="utf-8")
    new_year_first = (FIXTURES / "holiday-new-year-first.html").read_text(encoding="utf-8")
    christmas_alias = christmas_first.replace("Christmas Day", "Christmas")
    karori = christmas_alias.replace("New Year&#x27;s Eve", "Wednesday")
    paeroa = christmas_first.replace("Christmas Day", "Thursday")
    eve = (2026, 12, 24)
    for faulty in (christmas_first, new_year_first, christmas_alias, karori, paeroa,
                   new_year_first.replace("Christmas Day", "Christmas")):
        refuse(faulty, eve)
    for table in (christmas_first, christmas_alias, karori):
        assert run("hours", "test", [finder, table], date=(2025, 12, 25))["hours"][0]["hours"] == "Closed"
        refuse(table, (2025, 12, 26))
        refuse(table, (2026, 12, 25))
    refuse(branch.replace("Boxing Day", "Some Holiday"), (2026, 12, 23))

    weekdays = (paeroa.replace("Boxing Day", "Friday")
                .replace("New Year&#x27;s Eve", "Wednesday"))
    assert run("hours", "test", [finder, weekdays], date=eve)["hours"][0]["label"] == "Thursday"
    refuse(weekdays, (2026, 12, 23))
    yesterday_first = weekdays.replace(
        "<tr><th>Wednesday</th><td>7:00am - 8:00pm</td></tr>\n", ""
    ).replace("<tbody>", "<tbody><tr><th>Wednesday</th><td>Closed</td></tr>")
    refuse(yesterday_first, eve)
    relative = weekdays.replace("Thursday<span>Today</span>", "Today").replace("Friday", "Tomorrow")
    assert run("hours", "test", [finder, relative], date=eve)["hours"][1]["label"] == "Tomorrow"
    refuse(relative.replace("Saturday", "Tomorrow"), eve)
    tomorrow = branch.replace("Christmas Eve", "Christmas Eve<span>Tomorrow</span>")
    assert run("hours", "test", [finder, tomorrow])["hours"][1]["label"] == "Christmas Eve"
    refuse(tomorrow.replace("Christmas Day", "Christmas Day<span>Tomorrow</span>"), (2026, 12, 23))

    new_year = (weekdays.replace("Thursday", "New Year&#x27;s Eve")
                .replace("Friday", "New Year’s Day").replace("Saturday", "Day after New Year's Day"))
    assert run("hours", "test", [finder, new_year], date=(2026, 12, 31))
    refuse(new_year, (2026, 12, 30))
    refuse(new_year, (2027, 1, 1))
    jan_first = (new_year.replace("<tr><th>New Year&#x27;s Eve<span>Today</span></th><td>Closed</td></tr>\n", "")
                 .replace("New Year’s Day</th>", "New Year’s Day<span>Today</span></th>")
                 .replace("</tbody>", "<tr><th>Thursday</th><td>Closed</td></tr></tbody>"))
    assert run("hours", "test", [finder, jan_first], date=(2027, 1, 1))
    refuse(jan_first, (2027, 1, 2))

    malformed = christmas_alias.replace("<td>Closed</td>", "<div>Closed</div>")
    error = run("hours", "test", [finder, malformed], 6, source_url=store_url, date=eve)
    with TestCase().assertRaises(ValueError) as caught:
        cli.detail(malformed, cli.stores(finder)["test"])
    assert type(caught.exception) is ValueError
    assert error["message"] == "Incomplete or malformed opening hours rows"
    missing_today = branch.replace("<span>Today</span>", "")
    error = run("hours", "test", [finder, missing_today], 6)
    assert error["message"] == "Missing Today marker"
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
