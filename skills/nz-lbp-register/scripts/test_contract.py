#!/usr/bin/env python3
"""Offline public register contract and failure cases."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests" / "fixtures" / "search.html").read_text(encoding="utf-8")
NAME = ["--surname", "Sample"]


def read(args, page=PAGE):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2026, 12, 27, tzinfo=cli.timezone.utc)
        with patch.object(cli, "fetch_text", side_effect=[page]):
            return cli.run([*args, "--json"])


def fixtures():
    assert "over a day" in read(NAME, PAGE.replace("2025", "2020"))["meta"]["notice"]
    data = read(NAME)
    a, b = data["results"]
    assert a["licensed"] == "No" and a["town_city"] == "Example City"
    assert b["licensed"] == "Yes" and b["region"] == "Example Region"
    assert b["town_city"] is None and b["url"].endswith("000002")
    assert data["meta"]["returned"] == 2 and data["meta"]["paging_complete"] is None
    assert data["meta"]["retrieved_at"].endswith("Z") and "includeall=true" in data["meta"]["source_url"]
    number = PAGE.replace('value=""', 'value="BP000001"').replace('value="Sample"', 'value=""')
    args = ["--number", "bp000001"]
    assert read(args, number)["error"]["code"] == 6
    single = number[:number.rindex("<tr>")] + number[number.index("</tbody>"):]
    data = read(args, single)
    assert data["results"] == [a]
    assert "pid=BP000001&city=" in data["meta"]["source_url"]
    assert read(args, single.replace("BP000001", "BP000002"))["error"]["code"] == 6


def hostile():
    for args in ([], ["--number", "00001"], ["--surname", "abc%"], [*NAME, "--number", "E 00"]):
        assert read(args)["error"]["code"] == 2
    missing = PAGE.replace('<tbody style="">', "Sorry we could not find any records matching your search criteria.")
    assert read(NAME, missing)["error"]["code"] == 6
    for bad in ("", PAGE[:-15], PAGE.replace("Licensed?", "Current?"),
                PAGE.replace(">Yes<", ">Unclear<").replace(">No<", ">Unclear<"),
                PAGE.replace(" checked", ""), PAGE.replace("Sample", "Other"),
                PAGE.replace('<tbody style="">', '<tbody style=""><tr>'), PAGE.replace("</table>", '</table><a rel="next">'),
                PAGE.replace("/practitioner/", "//example.com/"), "Liquid error: failed" + PAGE):
        data = read(NAME, bad)
        assert not data["results"] and data["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        result = read(NAME, exc)
        assert result["error"]["code"] == code and not result["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "45"


def check_empty_results():
    import io
    from contextlib import redirect_stdout
    import json
    message = "<p>Sorry we could not find any records matching your search criteria.</p>"
    page = (SKILL / "tests/fixtures/empty.html").read_text()
    args = ["--surname", "Zzqxvzxq"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.SEARCH)):
        assert cli.run(args)["error"]["code"] == 6
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*args, *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No matching records listed" in out.getvalue()
    for bad in ("<template>" + message + "</template>", "<!--" + message + "-->", message + "<a rel='next'>Next</a>",
                message + "<a rel = next>Next</a>",
                message + "Unable to load", message + PAGE.split("<table")[1]):
        assert read(args, page.replace(message, bad))["error"]["code"] == 6
    macron = read(["--surname", "Ma\u0304zzqxvq"], page.replace("Zzqxvzxq", "Māzzqxvq"))
    assert "error" not in macron and "lname=M%C4%81zzqxvq" in macron["meta"]["source_url"]
    assert read(["--surname", "Other"], page)["error"]["code"] == 6


def regressions():
    for bad in (PAGE.replace("Yes", "Unclear"), PAGE.replace("000002", "000001"),
                PAGE.replace("000002", "bad-link")):
        data = read(NAME, bad)
        assert [r["licensed"] for r in data["results"]] == ["No"]
        assert data["meta"]["skipped"] == ["row 2 (Example 2 Sample)"]
        assert data["meta"]["skipped_count"] == 1 and "Skipped 1" in data["meta"]["notice"]
    args = ["--surname", "  O’Sample–Test  ", "--first-name", "Ma\u0304rie", "--city", "  Test  City "]
    fields = '<input name="fname" value="Mārie"><input name="city" value="Test City">'
    page = fields + PAGE.replace('value="Sample"', 'value="O&#39;Sample-Test"')
    data = read(args, page)
    assert len(data["results"]) == 2
    params = cli.parse_qs(cli.urlsplit(data["meta"]["source_url"]).query)
    assert params["lname"] == ["O'Sample-Test"] and params["city"] == ["Test City"] and params["fname"] == ["Mārie"]
    for field in ("Mārie", "Test City", "O&#39;Sample-Test"):
        assert read(args, page.replace(field, ""))["error"]["code"] == 6
    assert read(["--number", "BP123", "--city", "Test"])["error"]["code"] == 2
    assert read([*NAME, "--first-name", "*"])["error"]["code"] == 2
    empty = (SKILL / "tests/fixtures/empty.html").read_text()
    assert read(NAME + ["--city", "Test"], empty.replace("Zzqxvzxq", "Sample"))["error"]["code"] == 6
    assert read(["--surname", "Zzqxvzxq"], "<h2>Maintenance</h2>" + empty)["error"]["code"] == 6
    for name in ("Maintenance", "Unavailable"):
        page = f'<a href="?lname={name}">Link</a>' + empty.replace("Zzqxvzxq", name)
        assert read(["--surname", name], page)["meta"]["total"] == 0
        assert read(["--surname", name], "<p>Try <b>again</b> later</p>" + page)["error"]["code"] == 6
    for attrs in ("hidden", 'style="display: none"', 'aria-hidden="true"'):
        hidden = PAGE.replace("<tr>\n<td>", f"<tr {attrs}>\n<td>", 1)
        data = read(NAME, hidden)
        assert [r["licensed"] for r in data["results"]] == ["Yes"]
        assert data["meta"]["skipped"] == ["row 1 (hidden)"]
        assert "Example 1 Sample" not in str(data)
    number = empty.replace('value=""', 'value="BP000001"').replace('value="Zzqxvzxq"', 'value=""')
    for value in (" bp 000001 ", "BP–000001"):
        assert read(["--number", value], number)["meta"]["returned"] == 0


if __name__ == "__main__":
    regressions()
    check_empty_results()
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
