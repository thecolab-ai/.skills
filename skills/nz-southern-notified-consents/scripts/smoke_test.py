#!/usr/bin/env python3
"""Offline parser tests against stored fixtures, then one bounded live check."""
import io
import json
import re
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


CLOCK = None  # set to an ISO time to test at that moment


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(CLOCK).astimezone(tz)


def clock():
    return patch.object(cli, "datetime", Fixed) if CLOCK else nullcontext()


def ask(*argv, pages, code=0):
    """Run the CLI with every request answered from `pages` (address to text, exception or function of the request)."""
    def reply(url, **sent):
        found = pages[url]
        if isinstance(found, Exception):
            raise found
        return found(sent) if callable(found) else found
    out = io.StringIO()
    with clock(), patch.object(cli.nzfetch, "fetch_text", side_effect=reply), redirect_stdout(out), redirect_stderr(io.StringIO()):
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
    index, case = fixture("list.html"), fixture("green-island.html")
    island = f"{cli.INDEX}/dunedin-city-council-rm23185/"
    pages = {cli.INDEX: index, island: case}

    data = ask("cases", pages=pages)
    assert [row["stage"] for row in data["results"]] == ["submissions-closed"] + ["decisions"] * 5 and not data["meta"]["partial"]
    assert data["results"][0]["application_numbers"] == ["RM25.206", "RM25.177"] and data["meta"]["latest_data"] == "2026-12-03"
    assert data["results"][1]["page_url"] == island and "None currently" in str(data["meta"]["notes"])
    none = ask("cases", "--stage", "open", pages=pages)
    assert none["results"] == [] and "Notified applications open for submission" in none["meta"]["notes"][1] and "Southland" in none["meta"]["notes"][0]
    print("[PASS] fixture stages, two applications in one case, and an open list that says none")

    archived = ask("cases", "--stage", "archived", pages=pages)["results"]
    assert [row["page_url"] for row in archived if row["title"].startswith("Criffel")] == [None]
    assert [row["title"] for row in ask("cases", "--stage", "archived", "--search", "rm20280", pages=pages)["results"]] == ["Dunedin City Council - RM20.280"]
    assert ask("cases", "--search", "nobody", pages=pages)["results"] == []
    lost = ask("case", "16.093", pages=pages)
    assert lost["meta"]["partial"] and lost["results"][0]["documents"] == [] and lost["results"][0]["stage"] == "archived"
    print("[PASS] fixture archive, search and a broken link on the council's list")

    one = ask("case", "RM23185", pages=pages)
    row = one["results"][0]
    assert row["purpose"] == "Operation, closure, and aftercare of the Green Island Landfill" and row["location"].startswith("9 Brighton Road")
    assert "5 pm on 13 December 2024" in row["submission_deadline_text"][0] and row["page_updated"] == "2026-08-24"
    assert not any("Summary of Submissions" in str(doc["title"]) for doc in row["documents"]) and any("1 files that hold" in note for note in one["meta"]["notes"])
    ruled = ask("case", "RM23.185", "--section", "decision", "--limit", "3", pages=pages)
    assert ruled["meta"]["documents_matched"] == 10 and ruled["meta"]["documents_truncated"] and ruled["results"][0]["documents"][0]["published"] == "April 2025"
    print("[PASS] fixture case page, decision documents and files left out")

    ask("case", "RM99.999", pages=pages, code=2)
    ask("case", "landfill", pages=pages, code=2)
    ask("cases", "--stage", "granted", pages=pages, code=2)
    bare = index.replace("None currently", "", 1)
    ask("cases", "--stage", "open", pages={cli.INDEX: bare}, code=6)
    assert ask("cases", pages={cli.INDEX: bare})["meta"]["partial"]
    for said in ("There are no applications open for submission.", "None at present"):
        none = ask("cases", "--stage", "open", pages={cli.INDEX: index.replace("None currently", said, 1)})
        assert none["results"] == [] and said in str(none["meta"]["notes"]) and not none["meta"]["partial"]
    ask("cases", "--stage", "open", pages={cli.INDEX: index.replace("None currently", "Applications are listed here for 20 working days", 1)}, code=6)
    assert "1 of them match this search: Dunedin City Council - RM20.280" in str(ask("cases", "--search", "RM20.280", pages=pages)["meta"]["notes"])
    new = ask("cases", pages={cli.INDEX: index.replace("Awaiting hearing", "Hearing adjourned").replace("None currently", "Some Company Limited - RM26.001")})
    assert "Hearing adjourned" in str(new["meta"]["notes"]) and any(row["stage"] is None for row in new["results"])
    ask("cases", pages={cli.INDEX: index.replace("open for submission", "of interest")}, code=6)
    ask("case", "RM23.185", pages={**pages, island: cli.nzfetch.Blocked("HTTP 403")}, code=4)
    check_failures(pages, "cases")
    print("[PASS] fixture unknown case, changed headings, blocks and outages")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    result = live("cases", "--stage", "archived")
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result["error"]
        assert len(result["results"]) > 15 and all(row["application_numbers"] for row in result["results"])
        print("[PASS] live archived cases", len(result["results"]), "list updated", result["meta"]["latest_data"])
