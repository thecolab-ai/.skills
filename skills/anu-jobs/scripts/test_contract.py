#!/usr/bin/env python3
"""Offline ANU board and advert checks."""
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ROOT, BOARD, AD, NOW, fixtures

JOB = ["--job", "example"]
FIRST = BOARD.replace("of <b>1", "of <b>2").replace(
    "</html>", '<a rel="next" href="/jobs/search?page=2">2</a></html>')
SECOND = BOARD.replace("1&nbsp;-&nbsp;1</b> of <b>1", "2&nbsp;-&nbsp;2</b> of <b>2")
SECOND = SECOND.replace("example", "other").replace("Example", "Other")


def invoke(code, args=(), pages=(BOARD,), now=NOW):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_page", side_effect=pages), patch.object(cli.time, "sleep") as pause:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()
        if len(pages) == 2:
            pause.assert_called_once_with(5)
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_advert_facts():
    facts = ('<div id="sample" class="job-description"><p><strong>Classification: </strong>Level A'
             '<br><strong>Salary package: </strong>$50 – $60 per hour plus super'
             '<br><strong>Terms:</strong> Full time, 2 years</p><p>More details</p></div>')
    page = AD.replace("</html>", facts + "</html>")
    row = invoke(0, ["--job", cli.ROOT + "example"], [page])["results"][0]
    assert row["classification"] == "Level A" and row["terms"] == "Full time, 2 years"
    assert row["salary_package"] == "$50 – $60 per hour plus super"
    assert invoke(0, JOB, [AD])["results"][0]["salary_package"] is None
    assert invoke(0, JOB, [page.replace(facts, "<!--" + facts + "-->")])["results"][0]["terms"] is None
    for changed in (facts.replace("Full time", "<del>Full time</del>"),
                    facts.replace("</p>", "<br><strong>Terms:</strong> <em>Other</em></p>", 1),
                    facts.replace("Full time", "Full time, contact 02 5555 0101"),
                    facts.replace("Full time", "a@example.invalid"),
                    facts.replace("</p>", "<br><strong>Terms:</strong> Other</p>")):
        assert invoke(0, JOB, [page.replace(facts, changed)])["results"][0]["terms"] is None
    for url in (cli.URL, cli.ROOT + "example?x=1", cli.ROOT + "../apply", "https://example.org/jobs/example"):
        invoke(2, ["--job", url], [])


def check_partial():
    broken = FIRST.replace("Jan 20", "Feb 30")
    data = invoke(0, ["--title", "other"], [broken, SECOND])
    meta = data["meta"]
    assert meta["partial"] and meta["skipped"] == ["advert 1 (example)"] and meta["skipped_count"] == 1
    assert meta["total"] == 2 and meta["returned"] == 1 and data["results"][0]["slug"] == "other"
    invoke(6, ["--title", "example"], [broken, SECOND])
    invoke(6, pages=[broken, SECOND.replace("other", "example")])


def main():
    report = audit_skill(ROOT)
    fixtures()
    check_partial()
    check_advert_facts()
    data = invoke(0, ["--title", "OTH"], [FIRST, SECOND])
    assert data["meta"]["pages"] == data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["slug"] == "other" and data["meta"]["latest_data"] is None
    assert invoke(0, now=NOW.replace(day=21))["results"][0]["closing_date_in_past"]
    assert invoke(0, JOB, [AD], NOW.replace(minute=55))["results"][0]["closing_time_passed"]
    assert invoke(0, JOB, [AD])["meta"]["latest_data"] == "2026-12-14T23:52:40Z"
    for page, args, key in [(BOARD, [], "closing_on"), (AD, JOB, "closing_at")]:
        missing = "".join(s for s in page.splitlines(True) if "Closing " not in s)
        assert invoke(0, args, [missing])["results"][0][key] is None
    for args in (["--title", "xyz"], ["--title", ""], ["--job", "../foo"], ["--job", "search"], JOB + ["--title", "a"]):
        invoke(2, args)
    invoke(6, pages=[BOARD.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>')])
    misleading = FIRST.replace('rel="next"', 'rel="next" href="/jobs/search?page=3">3</a><a')
    invoke(6, pages=[misleading])
    for bad in (BOARD[:-20], BOARD.replace("Jan 20", "Feb 30"), BOARD.replace("dropdown-field-1", "x"),
                BOARD.replace("closing-on", "close"), FIRST.replace('rel="next"', "")):
        invoke(6, pages=[bad])
    for bad in (FIRST, SECOND.replace("other", "example"), SECOND.replace("of <b>2", "of <b>3")):
        invoke(6, pages=[FIRST, bad])
    for bad in (AD.replace("AEDT", "AEST"), AD.replace("2026-", "2030-"), AD.replace("/example", "/other"),
                AD.replace("23:55", "24:00"), AD.replace("job-component-location", "office")):
        invoke(6, JOB, [bad])
    invoke(4, pages=[cli.nzfetch.Blocked("403")])
    invoke(5, pages=[""])
    invoke(5, pages=[FIRST, cli.nzfetch.FetchError("timeout")])
    data = invoke(4, pages=[FIRST, cli.nzfetch.RateLimited("429", retry_after="15")])
    assert data["error"]["retry_after"] == "15"
    report["checks"].extend(["pagination", "multiple_categories", "missing_close", "AEDT", "stale", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


def check_empty_listing():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    data = invoke(0, pages=[empty])
    assert data["results"] == [] and data["meta"]["total"] == 0 and "listed" in data["meta"]["warning"]
    for bad in (empty.replace("No results found", "unavailable"), empty.replace("</html>", "maintenance</html>"),
                empty.replace("</html>", "Something went wrong</html>"),
                empty.replace("table-counts", "unknown"), empty.replace("</html>", FIRST),
                empty.replace("</html>", "<a rel=next>Next</a></html>"),
                BOARD.split("<article")[0].replace("1", "0") + "</html>"):
        invoke(6, pages=[bad])
    invoke(6, pages=[empty.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>')])
    invoke(6, pages=[empty.replace('<div id="jobs_search_results', '<div hidden id="jobs_search_results')])
    invoke(6, pages=["<noscript>" + empty + "</noscript>"])
    invoke(6, pages=[FIRST, empty])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(BOARD.encode(), "text/html", cli.URL + "?page=1")):
        assert cli.lookup([])["results"][0]["slug"] == "example"
    with patch.object(cli.time, "sleep"):
        for final, success in ((cli.URL + "/?page=2", True), (cli.URL, False),
                               (cli.URL + "?page=1", False), (cli.URL + "?page=2&page=1", False)):
            replies = [(FIRST.encode(), "text/html", cli.URL), (SECOND.encode(), "text/html", final)]
            with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
                data = cli.lookup([])
            if success:
                assert len(data["results"]) == 2
            else:
                assert data["error"]["code"] == 6 and not data["results"]
    for query in ("?page=1", "?page=3"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL + query)):
            assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty_listing()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
