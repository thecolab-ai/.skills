#!/usr/bin/env python3
"""Exercise date variants, source gaps and table failures offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixture
from contract_test import run_contract_test


def run(*args, page=PAGE, code=0):
    output = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def check():
    fixture()
    year = "2027"
    assert run(year)["meta"]["total"] == 2
    hit = run(year, "--state", "wa", "--month", "01", "--name", "WeSt")
    assert hit["meta"]["returned"] == 1 and not hit["meta"]["partial"]
    assert run(year, "--name", "& hills")["meta"]["partial"]
    for label in ("10", "$10 (solo entry only)", "10%", "0", "None", ""):
        page = PAGE.replace("16 Jan 27", "16 Jan").replace(
            'class="cellLink"></a></td>\n</tr>', f'class="cellLink">{label}</a></td>\n</tr>', 1)
        west, east = run(year, page=page)["results"]
        assert west["member_discount_label"] == (label or None) and east["member_discount_label"] is None
        with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(StringIO()) as output:
            assert cli.main([year, "--state", "WA"]) == 0
        assert "2027-01-16 (printed 16 Jan)" in output.getvalue()
        assert ("AUTRA member discount as printed " + label in output.getvalue()) == bool(label)
    for args in (("2028",), (year, "--page", "2"), (year, "--month", "13"), (year, "--state", "XX"),
                 (year, "--name", " "), (year, "--name", "absent"), (year, "--month", "7")):
        run(*args, code=2)
    for old, new in (("Venue", "State"), ("2027 EVENTS", "2026 EVENTS"), ("</html>", ""),
                     ("<tbody>", "<tbody hidden>"), ("<html>", '<a rel="next">'), ("upcoming-2027", "upcoming-2026"),
                     ("example-east", "sample-west"), ("<table", "<!--<table")):
        run(year, page=PAGE.replace(old, new), code=6)
    for stamp in ("16 Jan", "16 Jan 2027", "16-Jan-27", "16/01/2027"):
        row = run(year, page=PAGE.replace("16 Jan 27", stamp))["results"][0]
        assert row["start_date"] == "2027-01-16" and row["year_from_calendar"] == (stamp == "16 Jan")
    for old, new in (("16 Jan 27", "16 Jan 26"), ("16 Jan 27", "29 Feb 27"), ("Sample West", "&#xfffd;"),
                     ("Sample West", "<s>Sample West</s>"), ("WA", "XX"), ("<td ", "<td colspan=2 ")):
        bad = PAGE.replace(old, new, 1)
        result = run(year, page=bad)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"][0]["row"] == 1 and result["results"][0]["state"] == "VIC"
        run(year, "--state", "WA", page=bad, code=6)
    broken = PAGE.replace('sample-west"', 'sample" s-west=\'\'')
    assert run(year, page=broken)["results"][0]["url"] is None
    spaced = PAGE.replace("sample-west", "sample- west")
    assert run(year, page=spaced)["results"][0]["url"].endswith("sample-%20west")
    run(year, page=cli.nzfetch.Blocked("403"), code=4)
    run(year, page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="10")
    assert run(year, page=limited, code=4)["error"]["retry_after"] == "10"


def check_redirects():
    url = cli.source(2027)
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", alternate)):
        assert cli.fetch_text(url) == "page"
    for final in (url + "archive", url + "?page=2"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
            try:
                cli.fetch_text(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different listing")


if __name__ == "__main__":
    check_redirects()
    import re
    page = re.sub(r"(</tr>).*?</tbody>", r"\1</tbody>", PAGE, flags=re.S)
    run("2027", page=page, code=6)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    check()
    raise SystemExit(run_contract_test(ROOT))
