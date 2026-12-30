#!/usr/bin/env python3
"""Offline NZRAB register checks with de-identified markup."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests/fixtures"
PAGE = (FIXTURES / "search.html").read_text(encoding="utf-8")
DETAIL = (FIXTURES / "detail.html").read_text(encoding="utf-8")
NUMBER = PAGE.replace('value="Example"', 'value="9999999"')


def query(page=PAGE, term="Example", detail=DETAIL):
    with patch.object(cli, "fetch_text", side_effect=[page, detail]):
        return cli.run([term, "--json"])


def fixtures():
    result = query()
    assert result["meta"]["data_date"] == "unknown" and result["meta"]["total"] == 1
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["paging_complete"]
    row, = result["results"]
    assert row["first_name"] == "Sample" and row["last_name"] == "Example"
    assert row["number"] == "9999999" and row["status"] == "Expired"
    assert query(NUMBER, "9999999")["results"][0]["initial_registration"] == "1991"
    detailed = query(NUMBER, "9999999", DETAIL.replace("1991", "12-Dec-2001"))
    assert detailed["results"][0]["initial_registration"] == "12-Dec-2001"


def check_name_search():
    empty = (FIXTURES / "empty.html").read_text()
    for term, spelling in (("O’Example", "O'Example"), ("OExample", "O'Example"),
                           ("Exāmple–West", "Example-West")):
        miss = empty.replace("Zzxqvxxqzz", term)
        hit = PAGE.replace("Example", spelling)
        data = query(miss, term, hit)
        assert data["meta"]["searched_as"] == spelling and data["meta"]["original_query"] == term
        assert data["results"][0]["all_name_parts"] and data["results"][0]["last_name"] == spelling
        assert data["meta"]["source_url"] == cli.SEARCH + "?" + cli.urlencode({"ss": spelling})
        assert query(miss, term, PAGE)["error"]["code"] == 6  # alternate query dropped
        assert query(miss, term, cli.nzfetch.Blocked("wall"))["error"]["code"] == 4
        with patch.object(cli, "fetch_text", return_value=PAGE.replace("Example", term)) as fetch:
            assert cli.run([term])["results"][0]["all_name_parts"]
            fetch.assert_called_once()
    partial = query(PAGE.replace('value="Example"', 'value="Other Example"'), "Other Example")
    assert partial["results"][0]["all_name_parts"] is False
    assert "lack parts" in partial["meta"]["notice"]


def check_skipped():
    row = PAGE.split("<tbody>")[1].split("</tbody>")[0]
    bad = row.replace("9999999", "7777777").replace("Expired", "")
    page = PAGE.replace("<tbody>", "<tbody>" + bad)
    data = query(page)
    assert data["meta"]["skipped"] == ["NZRAB 7777777"] and data["meta"]["skipped_count"] == 1
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["number"] == "9999999"
    for odd in (bad.replace("<tr>", '<tr class="other">'), row.replace("Sample", "S\ufffd")):
        data = query(PAGE.replace("<tbody>", "<tbody>" + odd))
        assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 1
    assert query(PAGE.replace("<html>", "<html><title>Site unavailable</title>"))["error"]["code"] == 6
    assert query(page.replace('value="Example"', 'value="9999999"'), "9999999")["error"]["code"] == 6


def hostile():
    start = PAGE.index("<tr>", PAGE.index("<tbody>"))
    end = PAGE.index("</tr>", start) + len("</tr>")
    rows = "".join(PAGE[start:end].replace("9999999", str(9000000 + i)) for i in range(25))
    last = 'class="aspNetDisabled">Last'
    enabled = 'href="javascript:__doPostBack(&#39;page&#39;,&#39;&#39;)">Last'
    partial = (PAGE[:start] + rows + PAGE[end:]).replace(last, enabled)
    meta = query(partial)["meta"]
    assert not meta["paging_complete"] and meta["total"] is None and meta["returned"] == 25
    for bad in ("", PAGE[:-10], PAGE.replace("Reg Status", "Region"), PAGE.replace("9999999", "8", 1),
                PAGE.replace("active\">1", "active\">2"), PAGE.replace("<tr>\n", "<tr class='alt'>\n"),
                PAGE.replace(last, enabled), partial.replace(enabled, last, 1),
                PAGE.replace("Expired", ""), PAGE.replace('value="Example"', 'value="Other"')):
        result = query(bad)
        assert not result["results"] and result["error"]["code"] == 6
    for bad in (DETAIL.replace("1991", "yesterday"), DETAIL.replace("9999999", "1"),
                DETAIL.replace("Expired", "Registered")):
        assert query(NUMBER, "9999999", bad)["error"]["code"] == 6
    assert query(term=" ")["error"]["code"] == 2
    assert query(NUMBER.replace('value="9999999"', 'value="9"'), "9")["error"]["code"] == 2
    no_rows = PAGE.split("<nav>")[0] + "<h3>No results. Please refine your search.</h3></html>"
    assert query(no_rows)["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        result = query(exc)
        assert result["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "45"


def check_empty():
    import io
    import json
    from contextlib import redirect_stdout, redirect_stderr

    empty = (FIXTURES / "empty.html").read_text(encoding="utf-8")
    term = "Zzxqvxxqzz"
    url = cli.SEARCH + "?ss=" + term
    for flags in (["--json"], []):
        out = io.StringIO()
        reply = empty.encode(), "text/html", url
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(out), redirect_stderr(out):
            assert cli.main([term, *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] == url and data["meta"]["retrieved_at"]
        assert "No architects listed" in out.getvalue()
    for other in ("maintenance", "9999999"):
        assert query(empty.replace(term, other), other)["meta"]["total"] == 0
    reflected = empty.replace(term, "maintenance").replace(
        "<html>", '<html><form method="post" action="./Architect.aspx?ss=maintenance" id="form1">'
    ).replace("</html>", "</form></html>")
    result = query(reflected, "maintenance")
    assert result["results"] == [] and "error" not in result
    outage = reflected.replace("</form>", "<p>Under maintenance</p></form>")
    assert query(outage, "maintenance")["error"]["code"] == 6
    for extra in ("Unable to load", "<a rel='next' href='?page=2'>Next</a>", PAGE):
        assert query(empty.replace("</html>", extra + "</html>"), term)["error"]["code"] == 6
    for bad in (empty.replace("<h3 ", "<!--<h3 ").replace("</h3>", "</h3>-->"),
                empty.replace("hNoResults", "maintenance"), empty.replace(term, "Other"),
                empty.replace("</section>", "Error</section>")):
        assert query(bad, term)["error"]["code"] == 6
    for final in (cli.SEARCH, url + "&ss=Other", cli.ROOT + "/?ss=" + term):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", final)):
            assert cli.run([term])["error"]["code"] == 6


def check_detail_outage():
    for extra in ("<h1>Service unavailable</h1>", "<title>Under maintenance</title>", "<p>\ufffd</p>"):
        detail = DETAIL.replace("<html>", "<html>" + extra)
        assert query(NUMBER, "9999999", detail).get("error", {}).get("code") == 6, extra


if __name__ == "__main__":
    check_detail_outage()
    check_name_search()
    check_skipped()
    check_empty()
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
