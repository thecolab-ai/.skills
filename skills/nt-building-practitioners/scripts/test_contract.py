#!/usr/bin/env python3
"""Offline NT register tests."""
from datetime import date
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
HEADER, ROW, FOOTER = [SAMPLE[k] for k in ("header", "row", "footer")]
OLD = ROW.replace("101", "102").replace("ACTIVE", "EXPIRED")
PAGE = HEADER + ROW + OLD + FOOTER
ONE = HEADER.replace("Found: 2", "Found: 1") + ROW + FOOTER
DETAIL = ('<html><table class="table_info">' +
          "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in SAMPLE["detail"]) + "</table></html>")


def run(*args, search=PAGE, detail=DETAIL, year=2026, final=None, detail_url=None):
    replies = iter([(search, final), (detail, detail_url)])

    def reply(url, **kw):
        page, destination = next(replies)
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", destination or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as fetch:
        data = cli.run([*args, "--json"], date(year, 12, 23))
        for call in fetch.call_args_list:
            assert call.kwargs["allowed_hosts"] == {"www.ntlis.nt.gov.au"}
        if fetch.called:
            assert fetch.call_args_list[0].args[0].endswith("&status=")
        assert data["meta"]["retrieved_at"].endswith("Z")
        return data


def fixtures():
    by_name = ["--name", "Example"]
    reg = ["--registration", "123456cu"]
    data = run(*by_name)
    assert data["meta"]["total"] == 2 and data["meta"]["paging_finished"]
    assert [r["board_status"] for r in data["results"]] == ["ACTIVE", "EXPIRED"]
    assert data["meta"]["latest_data"] is None
    print("[PASS] fixture all statuses and repeated name")

    row, = run(*reg, search=ONE)["results"]
    assert row["active_periods"][1] == {"start": "2027-05-16", "end": "2030-06-27"}
    assert row["conditions_or_endorsements"] == "See linked registration"
    assert row == run(*by_name, "--record", "101")["results"][0]
    old = run(*by_name, "--record", "102", detail=DETAIL.replace("ACTIVE", "EXPIRED"), year=2031)
    assert old["results"][0]["board_status"] == "EXPIRED"
    print("[PASS] fixture exact registration, detail confirmation and periods")

    person = ONE.replace("Example Pty Ltd", "Example-Surname, First Middle")
    info = DETAIL.replace("Example Pty Ltd", "First Middle Example-Surname")
    result = run(*reg, search=person, detail=info)
    assert result["results"], result.get("error")
    assert result["results"][0]["name"] == "Example-Surname, First Middle"
    assert run(*by_name, "--record", "101", search=person, detail=info)["results"]
    for bad in ("Middle First Example-Surname", "First Example-Surname", "First Middle Other"):
        changed = info.replace("First Middle Example-Surname", bad)
        assert run(*reg, search=person, detail=changed)["error"]["code"] == 6
    print("[PASS] fixture only exact surname and given name inversion")

    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    assert run(*by_name, search=empty)["results"] == []
    assert run(*by_name, "--record", "101", search=empty)["error"]["code"] == 2
    for args in (["--name", " "], ["--registration", "123456"], reg, by_name + ["--record", "777"],
                 by_name + ["--page", "2"]):
        assert run(*args)["error"]["code"] == 2
    print("[PASS] fixture no results, bad record ID, ambiguous lookup and invalid input")

    for bad in ("", PAGE[:-8], PAGE.replace(OLD, ""), PAGE.replace("102", "101"),
                PAGE.replace("Category", "Changed"), ONE.replace("ACTIVE", "OTHER"),
                PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        assert run(*by_name, search=bad)["error"]["code"] == 6
    for a, b in (("ACTIVE", "EXPIRED"), ("Example Pty", "Different Pty"), ("123456CU", "123456ZU"),
                 ("16/05/2025", "16/05/2029"), ("27/06/2030", ""), ("Registration Number", "Number")):
        assert run(*reg, search=ONE, detail=DETAIL.replace(a, b))["error"]["code"] == 6
    assert run(*reg, search=ONE, year=2031)["error"]["code"] == 6
    hidden = DETAIL.replace("<table", "Unavailable<!--<table").replace("</table>", "</table>-->")
    assert run(*reg, search=ONE, detail=hidden)["error"]["code"] == 6
    print("[PASS] fixture stale, inconsistent, truncated and changed source")

    assert run(*by_name, search=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(*reg, search=ONE, detail=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    problem = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    error = run(*reg, search=ONE, detail=problem)["error"]
    assert error["code"] == 4 and error["retry_after"] == "30"
    print("[PASS] fixture blocked, timeout and 429")


def check_empty():
    import io
    from contextlib import redirect_stdout

    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (empty.encode(), "text/html", url)):
            assert cli.main(["--registration", "99999999CU"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No Board matches listed" in out.getvalue()
    results = cli.ROOT + "results.jsp?"
    for changed in ("name=Example", "name=Other&status=", "status=", "name=Example&status=ACTIVE"):
        assert run("--name", "Example", search=empty, final=results + changed)["error"]["code"] == 6
    assert run("--name", "Example Name", final=results + "status=&name=Example%20Name")["results"]
    assert run("--name", "Example", "--record", "101", detail_url=cli.ROOT + "result.jsp")["error"]["code"] == 6
    for extra in ("Unavailable", ROW, "<a rel='next'>Next</a>"):
        assert run("--name", "Example", search=empty.replace("<tbody>", "<tbody>" + extra))["error"]["code"] == 6
    for message in ("Search failed", "Error", "Please try again", "Offline"):
        assert run("--name", "Example", search=empty.replace("<h1>", message + "<h1>"))["error"]["code"] == 6


def check_requests():
    for term, expected in (("“Exāmple”", "Example"), ("O’Example–Jones", "O%27Example-Jones"),
                           ("O´Example", "O%27Example"),
                           ("   Example\u00a0  Ltd  ", "Example+Ltd")):
        result = run("--name", term, final=cli.ROOT + "results.jsp?name=" + expected + "&status=")
        assert result["meta"]["search_matches"] == 2
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    retry = run("--name", "Exāmple–Ltd", search=empty, detail=PAGE)
    assert retry["meta"]["search_url"].endswith("name=Example+Ltd&status=")
    assert len(retry["results"]) == 2 and "Retried with spaces" in retry["meta"]["warning"]
    assert run("--name", "Example–Ltd", search="Unavailable", detail=PAGE)["error"]["code"] == 6
    for reg in ("123456–cu", "123456 CU", "123456 - CU"):
        scope = DETAIL.replace("Works</th><td></td>", "Works</th><td>Class 1<br/>Class 2</td>")
        row, = run("--registration", reg, search=ONE, detail=scope)["results"]
        assert row["registration"] == "123456CU" and row["scope_of_works"] == "Class 1 Class 2"
    assert run("--registration", "123456CU", search=ONE)["results"][0]["scope_of_works"] is None
    assert run("--registration", "123-456CU")["error"]["code"] == 2


def check_partial():
    damaged = PAGE.replace("EXPIRED", "OTHER")
    assert run("--registration", "123456CU", search=damaged)["error"]["code"] == 6
    assert run("--name", "Example", search=damaged.replace("102", "101"))["error"]["code"] == 6
    merged = PAGE.replace("</a></td><td></td>", "</a><td>Private contact</td>", 1)
    partial = run("--name", "Example", search=merged)
    assert partial["meta"]["skipped"] == 1 and "Private contact" not in json.dumps(partial)
    shifted = PAGE.replace('<td><a href="result.jsp?id=101">Example Pty Ltd </a></td><td></td>',
                           '<td><a href="tel:000">Private contact</a></td>')
    assert "Private contact" not in json.dumps(run("--name", "Example", search=shifted))
    styled = ONE.replace("Example Pty Ltd", "<strong>Example</strong> Pty Ltd")
    assert run("--name", "Example", search=styled)["results"][0]["name"] == "Example Pty Ltd"
    for page in (PAGE.replace("ACTIVE", "OTHER"), PAGE.replace('href="result.jsp?id=101"', ""),
                 PAGE.replace("<td></td>", "", 1)):
        data = run("--name", "Example", search=page)
        row, = data["results"]
        meta = data["meta"]
        assert row["record"] == "102" and meta["search_matches"] == 2
        assert meta["returned"] == meta["skipped"] == 1
        assert "Example Pty Ltd" in meta["skipped_rows"][0] and meta["skipped_rows"][0] in meta["warning"]
        assert run("--name", "Example", "--record", "101", search=page)["error"]["code"] == 6
    assert run("--name", "Example", search=PAGE.replace('href="result.jsp?', 'href="other?'))["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    check_requests()
    check_partial()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        sys.exit(1)
    fixtures()
