#!/usr/bin/env python3
"""Check round labels, date precision and stale calendars without a network."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/calendar.html").read_text(encoding="utf-8")


def invoke(code, response, *args, day="2027-02-19"):
    with patch.object(cli, "read_text") as fetch, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(day)):
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = response
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE)
    assert data["meta"]["latest_data"] == "2027" and data["meta"]["total"] == 3
    first, second, group = data["results"]
    assert first["closing_date_passed"] and not second["closing_date_passed"]
    assert second["notes"] == ["Stage one note."] and second["fund_url"].endswith("/sample")
    assert first["results_due"] == "7 April 2027*" and first["results_label"] == "Results due by"
    assert group["opening_type"] == "Expressions of interest open" and group["round"] is None
    assert group["results_due"] == "Mid-August 2027" and group["fund_url"] is None
    assert invoke(0, PAGE, "--fund", "SAMPLE")["results"] == [first, second]
    intro = "<p>Dates &amp; details may change.</p><p>On this page:</p>"
    updated = PAGE.replace("<h2>Open", intro + "<h2>Open").replace(" - Round", " – Round")
    data = invoke(0, updated)
    assert data["meta"]["calendar_notes"] == ["Dates & details may change."]
    assert data["results"][0]["round"] == "2026/27 – Round 3"
    approx = invoke(0, PAGE.replace("Mid-August", "Mid–August"))["results"][-1]
    assert approx["results_due"] == "Mid–August 2027"
    banner = ('<div class="component header-notification"><p><p>Holiday hours.</p>'
              '<p>O<span>ur funding portal</span> is offline.</p></p><span>Close</span></div>')
    notice = invoke(0, banner + updated)
    assert notice["meta"]["site_notices"] == ["Holiday hours.", "Our funding portal is offline."]
    assert notice["meta"]["calendar_notes"] == data["meta"]["calendar_notes"]
    assert not invoke(0, "<!--" + banner + "-->" + PAGE)["meta"]["site_notices"]
    invoke(6, PAGE.replace(" - Round 4", " – Round 3"))
    invoke(6, PAGE.replace("</html>", "<a rel=next>More</a></html>"))
    broken = invoke(0, PAGE.replace("Round 3", "Round ?"))
    assert broken["results"] == [second, group]
    note = "2027 - Round 1 has a separate deadline."
    annotated = PAGE.replace("Stage one note.", note)
    assert invoke(0, annotated)["results"][0]["notes"] == [note]
    single = PAGE.replace("<h3>Test Group</h3>", "<h3>Test Group</h3><p>2027 - Round ?</p>")
    assert invoke(0, single)["results"] == [first, second]


def check_partial():
    rows = invoke(0, PAGE)["results"]
    for old, new in (("Applications open", "other"), ("18 January", "20 March"),
                     ("7 April", "7 January"), ("7 April", "� April"),
                     ("18 February", "<del>18 February</del>"), ("<li>Applications open: 18 January 2027</li>", "")):
        damaged = PAGE.replace(old, new, 1)
        data = invoke(0, damaged)
        m = data["meta"]
        assert m["total"] == 3 and m["returned"] == 2 and m["partial"] and m["skipped_count"] == 1
        assert m["skipped"] == ["Sample Fund (2026/27 - Round 3)"]
        assert data["results"] == rows[1:]
    group = PAGE.replace("Mid-August", "Mid-April")
    assert invoke(0, group)["results"] == rows[:2]
    invoke(6, group, "--fund", "Test Group")
    notices = group.replace("<h2>Open", "<p>Details to follow.</p><h2>Open")
    with patch.object(cli, "read_text", return_value=notices), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1 | Test Group (listing 1)" in out.getvalue() and "Details to follow." in out.getvalue()
    assert invoke(0, PAGE.replace("Sample Fund", ""))["meta"]["skipped_count"] == 2
    assert invoke(0, PAGE.replace("/sample", "/???"))["results"] == rows[2:]
    assert invoke(0, PAGE.replace("Stage one", "<del>Stage one</del>"))["results"] == rows[2:]
    assert invoke(0, PAGE.replace("Test Group", "Test Gr�up"))["results"] == rows[:2]
    assert invoke(0, PAGE.replace("2026/27 - Round 3", ""))["results"] == rows[1:]
    invoke(6, PAGE.replace("Applications close", "unknown"))
    invoke(6, "<!--" + PAGE + "-->")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_partial()
    invoke(2, PAGE, "--fund", "missing")
    invoke(2, PAGE, "--fund", " ")
    invoke(2, PAGE, "--page", "2")
    assert "dates have passed" in invoke(0, PAGE, day="2027-06-01")["meta"]["warning"]
    assert "dates have passed" in invoke(0, PAGE, day="2028-01-01")["meta"]["warning"]
    invoke(6, "")
    for old, new in (("Round 4", "Round 3"), ("<ul>", "<ol>"), ("</html>", ""),
                     ("<hr />", '<a rel="next">Next</a>'), ("Closed funding", "Past funding")):
        invoke(6, PAGE.replace(old, new, 1))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] arts calendar labels, notes, validity and failures")
    return 0


def check_empty():
    empty = PAGE.split("<h3>")[0] + "<h2>Closed funding rounds" + PAGE.split("<h2>Closed funding rounds")[1]
    invoke(6, PAGE.replace("h3>", "h4>"))
    invoke(6, empty.replace("<h2>Closed", "Unavailable<h2>Closed"))
    invoke(6, PAGE.replace("<h2>Open", "<p>Service unavailable</p><h2>Open"))
    invoke(6, PAGE.replace("<h2>Open", "<p><del>Dates changed</del></p><h2>Open"))
    assert invoke(0, empty)["results"] == []
    invoke(6, empty.replace("</html>", "<a href='?page=2'>Next</a></html>"))
    with patch.object(cli, "read_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No rounds listed" in out.getvalue()
    invoke(6, empty.replace("<h2>Closed", "<hr /><h2>Closed"))


def check_redirects():
    url = cli.URL
    body = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "text/html", url + "/")
        assert cli.read_text(url) == body
        fetch.return_value = (body.encode(), "text/html", url + "/maintenance")
        try:
            cli.read_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
