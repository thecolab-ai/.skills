#!/usr/bin/env python3
"""Offline checks for ACT registration rows, scope and errors."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(expected, page=SAMPLE, args=("--name", "advisory")):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_text", side_effect=[page]):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    for link in ('<a href="?page=2">2</a>', '<link rel="alternate next" href="/more">'):
        invoke(6, SAMPLE.replace("</html>", link + "</html>"))
    check_fixture()
    assert invoke(0)["meta"]["returned"] == 2
    for args in (["--name", "AUSCORPORATE"], ["--number", "654-592-926"], ["--number", "20 654 592 926"]):
        match, = invoke(0, args=args)["results"]
        assert match["registered_name"] == "Australian Corporate Advisory Pty Ltd"
    single = SAMPLE.replace(" (ABN)<br />654 592 926 (ACN)", "")
    assert invoke(0, single)["meta"]["rows_missing_number"]["9_digits"] == 1
    invoke(2, single, ["--number", "654592926"])
    blank = single.replace("20 654 592 926", "&nbsp;")
    assert invoke(0, blank)["results"][0]["identifiers_as_shown"] is None
    for args in (["--name", "   "], ["--name", "missing"], ["--number", "12"], ["--number", "123456789"],
                 ["--page", "2"], []):
        invoke(2, args=args)
    for a, b in (("Trading Name", "Other"), ("</html>", ""), ("</table>", ""), ("Company", ""),
                 ("www.parliament.act.gov.au", "example.org"),
                 ("</tbody>", '<a rel="next">Next</a></tbody>'), ("<td>Company", "<td></td><td>Company")):
        invoke(6, SAMPLE.replace(a, b))
    invoke(6, SAMPLE.replace("Delta-Advisory", "Australian-Corporate-Advisory"))
    invoke(6, "")
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, limited)["error"]["retry_after"] == "45"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_partial_register():
    result = invoke(0, args=["--number", "“20–654‑592\u00a0926”"])
    assert result["results"][0]["trading_name"] == "Auscorporate"
    invoke(2, args=["--number", "65459292²"])
    assert result["meta"]["skipped_count"] == 0 and not result["meta"]["partial"]
    assert invoke(2, args=["--name", "missing"])["meta"]["total"] == 2

    for old, new in (("654 592 926 (ACN)", "bad"), ("Company", "Unknown"),
                     ("<tr><td>Company", "<tr hidden><td>Company"),
                     ("<a href=", "<a title="), ("www.parliament.act.gov.au", "example.org"),
                     ("Auscorporate", "Aus\ufffdcorporate"), ("<td>Company", "<td></td><td>Company")):
        page = SAMPLE.replace(old, new, 1)
        data = invoke(0, page)
        assert [r["registered_name"] for r in data["results"]] == ["Delta Advisory"]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
        assert "Australian Corporate Advisory" in meta["skipped"][0]
        failure = invoke(6, page, ["--name", "Auscorporate"])
        assert failure["meta"]["skipped"] == meta["skipped"] and "partial" in failure["error"]["message"]

    unnamed = SAMPLE.replace("Australian Corporate Advisory Pty Ltd", "")
    assert "Auscorporate" in invoke(0, unnamed)["meta"]["skipped"][0]
    withdrawn = SAMPLE.replace("Delta Advisory", "<del>Delta Advisory</del>")
    assert "Delta Advisory" in invoke(0, withdrawn)["meta"]["skipped"][0]
    for query, code in (("advisory", 0), ("delta", 6)):
        with patch.object(cli, "fetch_text", return_value=withdrawn), redirect_stdout(io.StringIO()) as out, \
                redirect_stderr(io.StringIO()) as err:
            assert cli.main(["--name", query]) == code
        text = (err if code else out).getvalue()
        assert "Skipped 1" in text and "Delta Advisory" in text

    last = SAMPLE[SAMPLE.rindex("<tr>"):SAMPLE.index("</tbody>")]
    duplicate = invoke(0, SAMPLE.replace("</tbody>", last + "</tbody>"))
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["meta"]["total"] == 3
    assert duplicate["results"][0]["trading_name"] == "Auscorporate"
    for bad in ("<tbody hidden>", "<tbody>Unexpected layout", "<tbody><td>orphan</td>"):
        invoke(6, SAMPLE.replace("<tbody>", bad))


def check_header_and_profiles():
    separate = SAMPLE.replace("<tbody>", "<thead>").replace("</tr>", "</tr></thead><tbody>", 1)
    assert invoke(0, separate)["results"] == invoke(0)["results"]
    invoke(6, separate.replace("<thead>", "<thead hidden>"))
    invoke(6, separate.replace("Trading Name", "Other"))
    for bad in ('<a data-href=', '<a href="https://example.org/" data-href='):
        invalid = invoke(0, SAMPLE.replace("<a href=", bad, 1))
        assert invalid["meta"]["skipped_count"] == 1
        assert [r["registered_name"] for r in invalid["results"]] == ["Delta Advisory"]
    duplicate = SAMPLE.replace("Delta-Advisory", "Australian-Corporate-Advisory")
    damaged = duplicate.replace("667 068 760 (ACN)", "bad")
    failed = invoke(6, damaged, ["--name", "Auscorporate"])
    assert failed["meta"]["skipped_count"] == 2
    assert any("repeated profile" in item for item in failed["meta"]["skipped"])


def check_empty_listing():
    empty = SAMPLE.split("</tr>")[0] + "</tr></tbody></table></html>"

    missing = invoke(0, empty)
    assert missing["results"] == [] and "No lobbyists listed" in missing["meta"]["note"]
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--number", "654592926"]) == 0
    assert "No lobbyists listed" in out.getvalue() and cli.URL in out.getvalue()
    invoke(6, empty.replace("<table", "Unable to load register<table"))
    invoke(6, empty.replace("</html>", "<a rel='next'>Next</a></html>"))
    invoke(6, empty.replace("</tbody>", "Unavailable</tbody>"))
    invoke(6, SAMPLE.replace("<tr>", "<truncated>"))


def check_redirects():
    from unittest import TestCase

    url = cli.URL
    canonical = url + "/"
    invalid = (url + "/other", url + "?page=2")
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", canonical)
        assert cli.fetch_text(url) == "page"
        for final in invalid:
            fetch.return_value = (b"page", "text/html", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    check_header_and_profiles()
    check_partial_register()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("ACN and ABN, profile, missing fields, paging and failures")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
