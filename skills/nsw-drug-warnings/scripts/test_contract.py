#!/usr/bin/env python3
"""Offline NSW warning tests."""
from datetime import date
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import DAY, PAGE, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    for argv in [("--year", "2018"), ("--year", "2027"), ("--year", "2024"),
                 ("--find", " "), ("--find", "absent"), ("--page", "2")]:
        result = fixture(*argv)
        assert not result["results"] and result["error"]["code"] == 2
    for page in ("", PAGE[:-8], PAGE.replace("<li>", "<p>", 1), PAGE.replace("Issued", "Missing"),
                 PAGE.replace("<ul>", "<ul><del>").replace("</ul>", "</del></ul>"),
                 PAGE.replace("2026 - Public", "2025 - Public"), PAGE + '<a rel="next">'):
        assert fixture(page=page)["error"]["code"] == 6
    hidden = PAGE.replace("<li>", "<!--<li>", 1).replace("</li>", "</li>-->", 1)
    assert fixture("--find", "etomidate", page=hidden)["error"]["code"] == 2
    rollover = fixture(day=date(2027, 1, 1))
    assert rollover["meta"]["year"] == 2026 and "Historical" in rollover["meta"]["warning"]
    assert fixture("--year", "2027", day=date(2027, 1, 1))["error"]["code"] == 2
    older = PAGE.replace("Monday 14 December 2026", "Thursday 1 January 2026")
    current = PAGE.replace("2026 - Public", "2027 - Public") + '<a href="/aod/public-drug-alerts/Pages/2026.aspx">'
    with patch.object(cli, "read", side_effect=[current, older]):
        result = cli.lookup(["--year", "2026"], date(2027, 1, 1))
        assert "predates" in result["meta"]["warning"] and "Historical" in result["meta"]["warning"]
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup([], DAY)
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


def check_partial():
    first, second = fixture()["results"]
    for page in (PAGE.replace("Vape liquids", "<del>Vape liquids</del>"),
                 PAGE.replace("Issued", "Missing", 1), PAGE.replace("nov26.aspx", "nov26.pdf"),
                 PAGE.replace("[Issued", "[Issued 10 October 2026] [Issued", 1),
                 PAGE.replace("<li>", '<li hidden>', 1), PAGE.replace("href=", "missing=", 1)):
        result = fixture(page=page)
        assert result["results"] == [second]
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == 2
        assert meta["skipped"][0]["title"] == first["title"] and meta["skipped"][0]["position"] == 1
        assert meta["latest_data"] == second["updated"] and "Partial" in meta["warning"]
        assert fixture("--find", "etomidate", page=page)["error"]["code"] == 6
    broken = fixture(page=PAGE.replace("21 October", "01 October"))
    assert broken["results"] == [first]
    err = StringIO()
    with patch.object(cli, "lookup", return_value=broken), redirect_stderr(err), redirect_stdout(StringIO()):
        assert cli.main([]) == 0
    assert "Skipped 1" in err.getvalue() and second["title"] in err.getvalue()
    duplicate = PAGE.replace("</li>", "</li>" + PAGE[PAGE.index("<li>"):PAGE.index("</li>") + 5], 1)
    result = fixture(page=duplicate)
    assert result["results"] == [second] and result["meta"]["skipped_count"] == 2


def check_separators():
    for gap in ("\u200b", "&#160;", "<br>"):
        page = PAGE.replace("</li><li>", "</li>" + gap + "<li>")
        assert fixture(page=page)["results"] == fixture()["results"]


def check_hidden():
    for attr in ('hidden', 'aria-hidden="true"', 'style="display: none"'):
        hidden = PAGE.replace('nov26.aspx">', f'nov26.aspx" {attr}>')
        assert fixture(page=hidden)["results"] == fixture()["results"][1:]
        assert fixture("--find", "etomidate", page=hidden)["error"]["code"] == 6


def check_damaged_title():
    extra = '</a><a class="other" href="other.aspx">More'
    for text in ("Vape �iquids", "Vape liquids" + extra):
        page = PAGE.replace("Vape liquids", text)
        assert fixture(page=page)["results"] == fixture()["results"][1:]
        assert fixture("--find", "etomidate", page=page)["error"]["code"] == 6


def check_paging():
    page = PAGE.replace("</html>", '<a href="?page=2" rel = "nofollow next">More</a></html>')
    assert fixture(page=page)["error"]["code"] == 6


def check_empty():
    import re
    empty = re.sub(r"<li>.*?</li>", "", PAGE, flags=re.S)
    assert fixture(page=empty)["error"]["code"] == 6
    for target, code in ((cli.SOURCE.lower() + "#top", 0), (cli.ROOT, 6), (cli.SOURCE + "?page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", target)):
            assert cli.lookup([], DAY).get("error", {}).get("code", 0) == code
    assert fixture(page=PAGE.replace("li>", "div>"))["error"]["code"] == 6


if __name__ == "__main__":
    check_separators()
    check_hidden()
    check_damaged_title()
    check_paging()
    check_partial()
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    tests()
    print("[PASS] archived and stale lists, links, invalid inputs and outage cases")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
