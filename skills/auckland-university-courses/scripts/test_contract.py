#!/usr/bin/env python3
"""Exercise catalogue identity, row checks, pagination and network errors offline."""
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixture
from contract_test import run_contract_test

ARGS = ("test101g", "--year", "2027")


def check(code=0, page=PAGE, args=ARGS):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_text", side_effect=[page]):
        clock.now.return_value = datetime(2026, 12, 23)
        doc = cli.run([*args, "--json"])
    assert doc.get("error", {}).get("code", 0) == code, doc
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert not doc["results"]
    return doc


def tests():
    empty = PAGE.split("<tbody>")[0] + "<tbody></tbody>" + PAGE.split("</tbody>")[1]
    check(6, empty)
    check(6, empty.replace("</tbody>", "Unable to load</tbody>"))
    fixture()
    d = check()
    assert "p6_code=TEST+101G" in d["meta"]["source_url"]
    assert check(args=["“Tēst–101g”", "--year", "2027"])["meta"]["code"] == "TEST 101G"
    assert check(args=["Te’st‑101G", "--year", "2027"])["results"] == d["results"]
    check(6, "<template>" + PAGE + "</template>")
    assert d["meta"]["paging_complete"] and not d["meta"]["partial"]
    zero = PAGE.replace("15 POINTS", "0 POINTS")
    assert check(page=zero)["meta"]["points"] == 0
    check(6, PAGE.replace("15 POINTS", " POINTS"))
    special = zero.replace("TEST 101G", "TEST A01").replace("Stage 1", "Sub-Stage 1")
    d2 = check(page=special, args=["test a01", "--year", "2027"])
    assert d2["meta"]["code"] == "TEST A01" and d2["meta"]["points"] == 0
    assert "p6_code=TEST+A01" in d2["meta"]["source_url"]
    for args in (["abc"], ["../abc", "--year", "2027"], ["TEST101", "--year", "27"], [*ARGS, "--page", "2"]):
        check(2, args=args)
    notice = (ROOT / "tests/fixtures/empty.html").read_text()
    args = ["ZZZZZ987", "--year", "2026"]
    data = check(0, notice, args)
    assert not data["results"] and "No catalogue record listed" in data["meta"]["note"]
    check(6, notice.replace("2026", "2027"), args)
    check(6, notice.replace("ZZZZZ 987", "OTHER 987"), args)
    check(6, '<link rel="alternate next" href="/more">' + notice, args)
    for extra in ("Unavailable", "<table></table>", "<a rel='next'>Next</a>"):
        check(6, notice.replace("</main>", extra + "</main>"), args)
    check(6, notice.replace("<main", "<script><main").replace("</main>", "</main></script>"), args)
    for bad in ("", PAGE[:-12], PAGE.replace("</html>", '<a rel="next"></html>'),
                PAGE.replace('role="presentation">', 'role="presentation">Next'),
                PAGE.replace("2027", "2028"), PAGE.replace('id="CAMPUS"', 'id="TERM"'),
                PAGE.replace("2026-10", "2029-01"), PAGE.replace("101G", "102G", 1),
                PAGE.replace("V3.1", "unknown"), PAGE.replace("Scheduled", "Other")):
        check(6, bad)
    for old, new in (("11 March", "31 April"), ("11 March     2027", "11 March 2026"),
                     (">Example<", "><del>Example</del><"), ("<tr><td", "<tr hidden><td"),
                     ('headers="SEMESTER"', 'headers="CAMPUS"'), (">2027</td>", ">2026</td>"),
                     (">Semester One<", "><")):
        doc = check(page=PAGE.replace(old, new, 1))
        assert doc["results"] == d["results"][1:] and doc["meta"]["partial"]
        assert doc["meta"]["skipped_count"] == 1 and "row 1" in doc["meta"]["skipped"][0]
    row = next(s for s in PAGE.splitlines() if "Semester One" in s)
    assert check(page=PAGE.replace(row, row + row))["meta"]["skipped_count"] == 2
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    assert check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))["error"]["retry_after"] == "35"


def check_requirements():
    from contextlib import redirect_stdout
    import io

    section = ('<h2 class="t-Region-title">Course Prerequisites, Corequisites and  Restrictions</h2>'
               '<dl class="t-AVPList t-AVPList--leftAligned">'
               '<dt class="t-AVPList-label">Restriction</dt>'
               '<dd class="t-AVPList-value"><a-unsafe-html aria-hidden="true">'
               'Excludes &lt;a href=&quot;/course&quot;&gt;TEST 100&lt;/a&gt;</a-unsafe-html></dd>'
               '<dt class="t-AVPList-label">Corequisite</dt><dd class="t-AVPList-value">TEST 102</dd></dl>'
               '<table class="t-Report-pagination" role="presentation"></table><h2>Other</h2>')
    page = PAGE.replace("</h5>", "</h5>" + section)
    doc = check(page=page)
    assert doc["meta"]["requirements"] == [{"label": "Restriction", "text": "Excludes TEST 100"},
                                           {"label": "Corequisite", "text": "TEST 102"}]
    assert check()["meta"]["requirements"] is None
    # The catalogue sometimes links just the number, leaving the suffix outside.
    linked = page.replace("100&lt;/a&gt;", "100&lt;/a&gt;A/TEST 100B")
    assert check(page=linked)["meta"]["requirements"][0]["text"] == "Excludes TEST 100A/TEST 100B"
    for bad in (page.replace("TEST 102", "<del>TEST 102</del>"), page.replace('presentation">', 'presentation">next', 1),
                page.replace("Excludes", "&lt;template&gt;Withdrawn&lt;/template&gt;Excludes"),
                page.replace('t-AVPList--leftAligned">', 't-AVPList--leftAligned" hidden>'),
                page.replace("t-AVPList-value", "other", 1)):
        data = check(page=bad)
        assert data["results"] == doc["results"] and data["meta"]["requirements"] is None
        assert data["meta"]["skipped_count"] == 1 and "requirements" in data["meta"]["skipped"][0]
    with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
        assert cli.main(ARGS) == 0
    assert "Restriction | Excludes TEST 100" in out.getvalue()


def check_redirects():
    url = cli.URL + "?p0_catalogue_term=99&p0_catalogue_year=2026&p6_code=ZZZZZ+987"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.replace("+", "%20"))
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", url.split("&p6_code")[0])
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_requirements()
    check_redirects()
    tests()
    raise SystemExit(run_contract_test(ROOT))
