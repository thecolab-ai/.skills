#!/usr/bin/env python3
"""Offline checks for the Napier cruise layout, dates and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/cruise.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    start = '<div class="divtable-body asd tablefortabs clear">'
    before, body = PAGE.split(start)
    empty_page = before + start + '\n<div class="not-data"' + body.split('<div class="not-data"')[1]
    # The page always carries this box. Hidden, it says nothing about the list.
    assert invoke(empty_page)[0] == 6
    empty_page = empty_page.replace(' style="display: none;"', "")
    code, empty = invoke(empty_page)
    assert code == 0 and empty["results"] == []
    assert "No cruise calls listed" in empty["meta"]["note"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=empty_page):
        assert_empty_text(cli.main, [], "No cruise calls listed")
    for wrap in ("<!--{}-->", "<template>{}</template>", "<span hidden>{}</span>"):
        assert invoke(empty_page.replace("No Data Found", wrap.format("No Data Found")))[0] == 6
    for extra in ("<p>Unable to load schedule</p>", "<tr><td>", "<p>Try later</p>"):
        assert invoke(empty_page.replace(start, start + extra))[0] == 6
    for extra in ("<a class='next' href='?p=2'>2</a>", "<p>Schedule unavailable</p>"):
        assert invoke(empty_page.replace("</html>", extra + "</html>"))[0] == 6
    assert invoke(PAGE.replace("</html>", "<a class='next' href='?p=2'>2</a></html>"))[0] == 6
    code, data = invoke(PAGE, "--vessel", "sea", "--date", "2099-01-01")
    assert code == 0 and data["meta"]["total"] == 1 and data["meta"]["page_updated"] is None
    row, = data["results"]
    assert row["disembarkation_eta"] == "2099-01-01T08:30" and row["etd"] == "2099-01-01T16:30"
    assert row["vessel"] == "Test & Sea" and row["to"] is None
    assert row["passengers"] == 123 and row["crew"] is None and row["berth"] == "4"
    assert invoke(PAGE, "--vessel", "ghost")[0] == 2
    assert invoke(PAGE, "--vessel", " ")[0] == 2
    assert invoke(PAGE, "--date", "2099-01-02")[0] == 2
    assert invoke(PAGE, "--date", "2099-02-29")[0] == 2
    overnight = PAGE.replace("Thu 01-Jan |", "Wed 31-Dec |").replace(">4<", "><").replace(">123<", ">1,234<")
    code, data = invoke(overnight, "--date", "2098-12-31")
    assert code == 0
    row, = data["results"]
    assert row["passengers"] == 1234 and row["berth"] is None and row["etd"].startswith("2099-01-01")
    multi = PAGE.replace("Thu 01-Jan-2099", "Sat 03-Jan-2099").replace(">123<", ">To be notified<")
    assert invoke(multi)[1]["results"][0]["passengers"] is None
    start = PAGE.index('<div class="row row-1">')
    end = PAGE.index('<div class="not-data"')
    duplicate = PAGE[start:end].replace("row-1", "row-2", 1)
    other = duplicate.replace("row-2", "row-3").replace("Test &amp; Sea", "Silver")
    code, data = invoke(PAGE[:end] + duplicate + other + PAGE[end:])
    assert code == 0 and len(data["results"]) == 2 and data["meta"]["partial"]
    assert data["meta"]["total"] == 3 and "[2]" in data["meta"]["note"]
    conflict = duplicate.replace(">123<", ">234<")
    code, data = invoke(PAGE[:end] + conflict + other + PAGE[end:])
    assert code == 0 and [r["vessel"] for r in data["results"]] == ["Silver"]
    assert "[1, 2]" in data["meta"]["note"]
    assert invoke(PAGE[:end] + conflict + other + PAGE[end:], "--vessel", "sea")[0] == 6
    assert invoke(PAGE[:end] + conflict + PAGE[end:])[0] == 6
    for bad in ("", PAGE[:-10], PAGE.replace("2099", "2009"), PAGE.replace("8:30", "17:00"),
                PAGE.replace("row-1", "row-2"), PAGE.replace("Thu 01-Jan |", "Fri 31-Dec |"),
                PAGE.replace("PASS", "PAX"), PAGE.replace("cell-11", "cell-12"),
                PAGE.replace("not-data", "next"),
                PAGE + '<a rel="next">Next page</a>'):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
