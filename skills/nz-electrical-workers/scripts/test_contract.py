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
        clock.now.return_value = cli.datetime(2025, 1, 13, tzinfo=cli.timezone.utc)
        with patch.object(cli, "read_source", side_effect=[page]):
            return cli.run([*args, "--json"])


def fixtures():
    data = read(NAME)
    a, b = data["results"]
    assert a["licensed"] == "No" and a["registration_numbers"] == ["E 000000", "EST 000001"]
    assert b["licensed"] == "Yes" and b["registration_numbers"] is None
    assert b["town_city"] is None and b["url"].endswith("000002")
    assert data["meta"]["returned"] == 2 and data["meta"]["paging_complete"] is None
    assert data["meta"]["retrieved_at"].endswith("Z") and "includeall=true" in data["meta"]["source_url"]
    single = PAGE[:PAGE.rindex("<tr>")] + PAGE[PAGE.index("</tbody>"):]
    single = single.replace('value=""', 'value="EST 000001"').replace('value="Sample"', 'value=""')
    assert read(["--number", "est – 000001"], single)["results"] == [a]
    data = read(["--number", "est000001"], single)
    assert data["results"] == [a]
    assert "rnumber=EST+000001&pid=&includeall=true" in data["meta"]["source_url"]
    assert read(["--number", "EST000001"], single.replace("EST  000001", "EST  000002"))["error"]["code"] == 6


def check_rows():
    import io
    from contextlib import redirect_stdout

    for bad in (PAGE.replace("Yes", "Unknown"), PAGE.replace("Example 2", "Ex�"),
                PAGE.replace("<td>Yes</td>", ""), PAGE.replace("000002", "broken")):
        data = read(NAME, bad)
        assert [row["licensed"] for row in data["results"]] == ["No"]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"][0].startswith("row 2 ")
    with patch.object(cli, "read_source", return_value=bad), redirect_stdout(io.StringIO()) as out:
        assert cli.main(NAME) == 0
    assert "Partial. Skipped 1 row 2" in out.getvalue()
    duplicate = PAGE[PAGE.rindex("<tr>"):PAGE.index("</tbody>")]
    damaged = duplicate.replace("Yes", "Unclear")
    data = read(NAME, PAGE.replace("</tbody>", damaged + "</tbody>"))
    assert [r["licensed"] for r in data["results"]] == ["No"]
    assert data["meta"]["skipped_count"] == 2
    assert read(NAME, "<h1>Scheduled maintenance</h1>" + PAGE)["error"]["code"] == 6
    assert read(NAME, PAGE.replace("Example 2", "Ex&#xfffd;"))["meta"]["skipped_count"] == 1
    literal = PAGE.replace("Sample", "O’Mātai")
    assert len(read(["--surname", "O’Mātai", "--literal"], literal)["results"]) == 2
    meta = read(NAME, PAGE.replace("</tbody>", duplicate + "</tbody>"))["meta"]
    assert meta["returned"] == 1 and meta["skipped_count"] == 2
    assert "error" in read(NAME, '<p role="alert">Service unavailable</p>' + PAGE)
    page = PAGE.replace("Sample", "O&#39;Mātai-West")
    assert len(read(["--surname", "O’Ma\u0304tai‑West"], page)["results"]) == 2
    assert read(["--surname", "O’Matai-West"], page)["error"]["code"] == 6


def hostile():
    for args in ([], ["--number", "00001"], ["--surname", "abc%"], [*NAME, "--number", "E 00"]):
        assert read(args)["error"]["code"] == 2
    missing = PAGE.replace("<tbody>", "Sorry we could not find any records matching your search criteria.")
    assert read(NAME, missing)["error"]["code"] == 6
    for bad in ("", PAGE[:-15], PAGE.replace("Licensed?", "Current?"),
                PAGE.replace("Yes", "Unclear").replace(">No<", ">Unclear<"), PAGE.replace(" checked", ""), PAGE.replace("Sample", "Other"),
                PAGE.replace("<tbody>", "<tbody><tr>"), PAGE.replace("</table>", '</table><a rel="next">'),
                PAGE.replace("/EW/", "//example.com/"), "Liquid error: failed" + PAGE):
        data = read(NAME, bad)
        assert not data["results"] and data["error"]["code"] == 6
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2025, 1, 13, tzinfo=cli.timezone.utc)
        def reply(url, **kwargs):
            return PAGE.encode(), "text/html", url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as mock_fetch:
            res = cli.run([*NAME, "--json"])
            assert "error" not in res
            assert mock_fetch.call_args.kwargs.get("timeout", 0) >= 45
            assert mock_fetch.call_args.kwargs.get("max_bytes", 0) >= 2_000_000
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
    args = ["--surname", "Zzqxxvzz"]
    with patch.object(cli, "read_source", return_value=page.replace("Zzqxxvzz", "Mātai")):
        result = cli.run(["--surname", "Ma\u0304tai"])
        assert result.get("error") is None and "lname=M%C4%81tai" in result["meta"]["source_url"]
    for extra in ("<h1>Scheduled maintenance</h1>", '<input name="city" value="Invercargill">', '<p role="alert">Search service unavailable</p>'):
        with patch.object(cli, "read_source", return_value=extra + page):
            assert cli.run(args).get("error", {}).get("code") == 6
    for flags in (["--json"], []):
        with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*args, *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No matching records listed" in out.getvalue()
    for bad in ("<!--" + message + "-->", message + "<a rel='next'>Next</a>",
                message + "Maintenance", message + "Unable to load", message + PAGE.split("<table")[1]):
        with patch.object(cli, "read_source", return_value=page.replace(message, bad)):
            assert cli.run(args)["error"]["code"] == 6
    with patch.object(cli, "read_source", return_value=page):
        assert cli.run(["--surname", "Other"])["error"]["code"] == 6


def check_redirects():
    empty = (SKILL / "tests/fixtures/empty.html").read_bytes()
    for drop, code in (("", 0), ("lname=Zzqxxvzz", 6), ("includeall=true", 6), ("rnumber=", 6)):
        def reply(url, **kwargs):
            base, query = url.split("?")
            fields = [part for part in reversed(query.split("&")) if part != drop]
            return empty, "text/html", base + "?" + "&".join(fields)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            assert cli.run(["--surname", "Zzqxxvzz"]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_rows()
    check_redirects()
    check_empty_results()
    assert "Stale" in read(NAME, PAGE.replace("2025", "2020"))["meta"]["notice"]
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
