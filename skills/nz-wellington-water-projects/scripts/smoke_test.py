#!/usr/bin/env python3
"""Offline parser tests against stored fixtures, then one bounded live check."""
import io
import json
import re
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def ask(*argv, pages, code=0):
    """Run the CLI with every request answered from `pages` (address to text or exception)."""
    def reply(url, **_):
        found = pages[url]
        if isinstance(found, Exception):
            raise found
        return found
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=reply), redirect_stdout(out), redirect_stderr(io.StringIO()):
        got = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert got == code, (argv, got, data.get("error"))
    assert data["meta"]["source_url"] and data["meta"]["publisher"] and data["meta"]["retrieved_at"].endswith("Z")
    assert "status" not in data
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_failures(pages, *argv):
    """Blocks, outages, a moved page and damaged replies are errors, never empty answers."""
    first = next(iter(pages))
    errors = cli.nzfetch
    limited = ask(*argv, pages={**pages, first: errors.RateLimited("HTTP 429", retry_after="50")}, code=4)
    assert limited["error"]["retry_after"] == "50"
    ask(*argv, pages={**pages, first: errors.Blocked("HTTP 403")}, code=4)
    ask(*argv, pages={**pages, first: errors.FetchError("timed out")}, code=5)
    ask(*argv, pages={**pages, first: errors.UnexpectedReply("HTTP 404")}, code=6)
    for damaged in ("", "<html><body>Something else</body></html>", "[]", "{}"):
        ask(*argv, pages={**pages, first: damaged}, code=6)


def check_fixtures():
    pages = {cli.INDEX: fixture("projects.html"), cli.INDEX + "/tbwm": fixture("project.html")}

    data = ask("projects", pages=pages)
    dates = [row["last_updated"] for row in data["results"]]
    assert len(dates) == 8 == data["meta"]["projects_in_list"] and dates == sorted(dates, reverse=True) and dates[0] == "2026-12-23"
    assert [row["project_id"] for row in ask("projects", "--place", "tītahi bay", pages=pages)["results"]] == ["tbwm"]
    assert [row["suburbs"] for row in ask("projects", "--place", "Tawa", pages=pages)["results"]] == [[]], "a project with no suburb tag is found by its title"
    assert {row["stage"] for row in ask("projects", "--stage", "completed", pages=pages)["results"]} == {"Completed"}
    assert all("New Builds" in row["types"] for row in ask("projects", "--type", "new builds", pages=pages)["results"])
    assert len(ask("projects", "--since", "2026-12-20", pages=pages)["results"]) == 2
    assert ask("projects", "--limit", "2", pages=pages)["meta"]["truncated"]
    print("[PASS] fixture project list, filters and limit")

    for nothing in (("--stage", "Paused"), ("--place", "Karori")):
        empty = ask("projects", *nothing, pages=pages)
        assert empty["results"] == [] and empty["meta"]["matched"] == 0
    for bad in (("projects", "--stage", "cancelled"), ("projects", "--type", "roads"), ("projects", "--since", "last week"),
                ("projects", "--place", ""), ("project", "no such project"), ("project", "upgrades")):
        ask(*bad, pages=pages, code=2)
    print("[PASS] fixture genuine no-match answers and refused filters")

    row, = ask("project", "tbwm", pages=pages)["results"]
    assert (row["start_date"], row["end_date"], row["updates_published"]) == ("2026-03-23", "2027-06-30", 3)
    assert row["updates"][0]["date"] == "2026-11-27" and row["updates"][0]["title"].startswith("Reinstatement - Downes Street") and row["updates"][0]["text"]
    assert len(ask("project", "Titahi Bay water main renewals", "--updates", "1", pages=pages)["results"][0]["updates"]) == 1
    single = pages[cli.INDEX + "/tbwm"]
    odd = ask("project", "tbwm", pages={**pages, cli.INDEX + "/tbwm": single.replace("16/11/26", "mid November")})
    assert odd["meta"]["partial"] and len(odd["results"][0]["updates"]) == 2 and odd["results"][0]["updates_published"] == 3
    loose = ask("project", "tbwm", pages={**pages, cli.INDEX + "/tbwm": single.replace("30/06/2027", "Mid 2027")})
    assert loose["results"][0]["end_date"] == "Mid 2027" and not loose["meta"]["partial"]
    ask("project", "tbwm", pages={**pages, cli.INDEX + "/tbwm": single.replace("data-update", "data-other")}, code=6)
    ask("project", "tbwm", pages={**pages, cli.INDEX + "/tbwm": "<html><body><h1>Page not found</h1></body></html>"}, code=6)
    ask("project", "tbwm", pages={**pages, cli.INDEX + "/tbwm": cli.nzfetch.FetchError("timed out")}, code=5)
    print("[PASS] fixture project dates, updates and changed project pages")

    broken = pages[cli.INDEX].replace("23 December 26", "Christmas", 1)
    part = ask("projects", pages={cli.INDEX: broken})["meta"]
    assert part["partial"] and part["matched"] == 7 and part["skipped"][0]["record"].startswith("IAF")
    check_failures(pages, "projects")
    print("[PASS] fixture odd record, blocks, outages and changed formats")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    result = live("projects", "--place", "Newtown")
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result["error"]
        assert result["meta"]["projects_in_list"] > 20 and not result["meta"]["partial"], result["meta"]["skipped"]
        print("[PASS] live projects", result["meta"]["projects_in_list"], "latest page update", result["meta"]["latest_data"])
