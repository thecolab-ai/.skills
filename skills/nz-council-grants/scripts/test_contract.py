#!/usr/bin/env python3
"""Check reduced SmartyGrants HTML with substituted titles, dates and links."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "rounds.html").read_text(encoding="utf-8")
NOTICE = (FIX / "notice.html").read_text(encoding="utf-8")


def run(key="nelson", code=0, source=PAGE, args=(), fetched=True):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_page", side_effect=[source]) as fetch, redirect_stdout(output):
        clock.now.return_value = datetime(2026, 12, 24)
        assert cli.main([key, *args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert fetch.call_count == int(fetched)
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["returned"] == sum(len(i["rounds"]) for i in data["results"])
        assert data["meta"]["total"] >= data["meta"]["returned"] + data["meta"]["skipped_count"]
        assert data["meta"]["paging_complete"]
    return data


def checks():
    current, upcoming = run()["results"]
    assert current["rounds"][0]["closing"].startswith("5:00am") and current["rounds"][1]["closing"] is None
    row, = upcoming["rounds"]
    assert row["opening"].startswith("midnight (start") and row["closing"].startswith("midnight (end")
    assert row["url"] == "https://ncc.smartygrants.com.au/Example"
    assert cli.local_time(row["closing"], False) == datetime(2027, 3, 1)
    assert cli.local_time("9:00am 5 January 2027 (NZDT)", True) == datetime(2027, 1, 5, 9)
    notice = run("napier", source=NOTICE)
    assert notice["results"] == [] and "no rounds" in notice["meta"]["note"]
    run(code=6, source=cli.CARD.sub("", PAGE))
    run(code=6, source=cli.CARD.sub("", PAGE, count=2))
    run("napier", 6, NOTICE.replace("<h2>", "<h2>Rounds</h2><h2>"))
    conflict = '<h2 class="new" id="sgCurrentRounds">Current Rounds</h2>'
    run("napier", 6, NOTICE.replace("<h2>", conflict + "<h2>"))
    run("napier", 6, NOTICE.replace("<h2>", "<p>Error loading rounds.</p><h2>"))
    other = run("queenstown-lakes", source=(FIX / "queenstown-lakes.html").read_text())
    assert not other["results"] and "no rounds" in other["meta"]["note"]
    run("napier", 6, NOTICE.replace("<h2>", "Unable to load<h2>"))
    run("missing", 2, fetched=False)
    run("napier", 6, NOTICE.replace("no rounds", "something else"))
    for old in (PAGE.replace("June 2027", "June 2026"), PAGE.replace("1 January 2027", "1 January 2026")):
        assert "has passed" in run(source=old)["meta"]["note"]
    for bad in ("", PAGE[:-11], PAGE.replace("sgUpcomingRounds", "sgOther"),
                PAGE.replace("chooseform", "new", 1), PAGE.replace("</main>", '<a rel="next"></a></main>'),
                PAGE.replace("Submissions", "New format")):
        run(code=6, source=bad)
    run(code=4, source=cli.nzfetch.Blocked("403"))
    run(code=5, source=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, source=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


def check_queries():
    data = run("“Nēlson”", source=PAGE.replace("Test Fund", "Tūku’s Fund–27"), args=("--search", "Tukus Fund-27"))
    assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 1
    assert data["results"][0]["rounds"][0]["title"] == "Tūku’s Fund–27"
    run(code=2, args=("--search", " ’ "), fetched=False)
    run(code=2, args=("--search", "other"))
    assert run("napier", source=NOTICE, args=("--search", "example"))["meta"]["total"] == 0
    assert run("“Nēlson”")["meta"]["total"] == 3
    window = "QLDC funding rounds open for applications from 2-9 May each year."
    empty = (FIX / "queenstown-lakes.html").read_text()
    result = run("Queenstown Lakes", source=empty.replace("<h2>", f"<p>{window}\xa0</p><h2>"))
    assert not result["results"] and window == result["meta"]["annual_window"]
    assert window in result["meta"]["note"] and "no rounds" in result["meta"]["note"]
    run("napier", 6, NOTICE.replace("<h2>", "Under maintenance<h2>"))
    orphan = '<a href="/Lost">Find out more about Lost...</a>'
    run(code=6, source=PAGE.replace("</h1>", "</h1>" + orphan))
    run("napier", 6, NOTICE.replace("</h1>", "</h1>" + orphan))
    for old, new, name in (("5:00am", "Undated", "Test Fund"), ("NZST", "NZDT", "Test Fund"),
                           ("28 February 2027", "28 December 2026", "Example"),
                           ("/Example", "//other.invalid", "Example"), ("/TestFund", "/other", "Test Fund"),
                           ("Submissions close", "Closes", "Test Fund"), ("/Enquiry", "/TestFund", "Enquiry")):
        bad = PAGE.replace(old, new, 1)
        result = run(source=bad)
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and name in m["skipped"][0]
        assert m["returned"] == 2 and m["total"] == 3
        run(code=6, source=bad, args=("--search", name))
    duplicate = run(source=PAGE.replace("/Enquiry", "/TestFund"))
    assert duplicate["meta"]["skipped"] == ["Current Rounds / Test Fund", "Current Rounds / Enquiry"]
    assert duplicate["meta"]["returned"] == 1
    run(code=6, source=PAGE.replace("/Example", "/TestFund"), args=("--search", "Test Fund"))
    corrupt = run(source=PAGE.replace("Test Fund", "T\ufffdst Fund"))
    assert corrupt["meta"]["returned"] == 2 and corrupt["meta"]["skipped_count"] == 1


def check_redirects():
    from unittest import TestCase
    url = cli.SOURCES["napier"][1]
    equivalent = url.rstrip("/")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch_page(url) == "page"
    for target in (url + "maintenance", cli.SOURCES["nelson"][1]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


if __name__ == "__main__":
    check_queries()
    check_redirects()
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
