#!/usr/bin/env python3
"""Offline checks for dates, charge and duration alignment and funding context."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures
from contract_test import run_contract_test


def check(code, args=(), page=PAGE, day="2026-03-31"):
    with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(day)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixtures()
    data = check(0, ["--search", "lat"])
    assert data["meta"]["total"] == 10 and data["meta"]["returned"] == 3
    assert [r["total_nzd_incl_gst"] for r in data["results"]] == ["10.01", "20.11", "30.33"]
    assert check(0, ["--search", "late"])["results"][0]["table"] == 2
    assert "not covered" in data["meta"]["table_two_funding"][0]
    for args in (["--search", ""], ["--search", "missing"], ["--page", "2"]):
        check(2, args)
    check(0, day="2027-06-30")
    assert "Stale" in check(0, day="2027-07-01")["meta"]["note"]
    check(6, day="2024-06-30")
    for old, new in (("including GST", "plus GST"), ("not covered", "covered"), ("</tr>", ""),
                     ("30 June 2027", "30 June 2028"), ("</html>", ""), ("Late fee", "Unknown"),
                     ("<html>", '<html><link REL = next href="?offset=12">'), ("<html>", '<html><a rel="next">')):
        check(6, page=PAGE.replace(old, new, 1))
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))


def fee_answers():
    page = PAGE.replace("Test renewal", "To renew a practising certificate").replace(
        "ITE test", "Issue (ITE) graduates").replace("(LAT)", "(LAT) valid for:")
    for query, amount in (("renewal", "12.00"), ("review fee", "4.56"), ("ITE graduate", "12.01"),
                          ("2–year LAT", "20.11"), ("LAT one year", "10.01"), ("3 yrs", "30.33")):
        charge, = check(0, ["--search", query], page)["results"]
        assert charge["total_nzd_incl_gst"] == amount
    for old, new, name in (("$20.11", "", "two years"), ("$7.89", "$7.899", "Overseas"),
                           ("$12.00", "12.00", "renewal")):
        broken = PAGE.replace(old, new)
        data = check(0, page=broken)
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and name in m["skipped"][0]
        assert len(data["results"]) == 9 and data["results"][-2]["table"] == 2
        check(6, ["--search", name], broken)
    remaining = check(0, ["--search", "LAT"], PAGE.replace("$20.11", ""))["results"]
    assert [r["total_nzd_incl_gst"] for r in remaining] == ["10.01", "30.33"]
    unnamed = check(0, page=PAGE.replace("Test review", ""))
    assert unnamed["meta"]["skipped"] == ["Table 2 row 2 (unknown charge)"]
    assert len(unnamed["results"]) == 9
    with patch.object(cli, "fetch_text", return_value=PAGE.replace("$20.11", "")), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--search", "LAT"]) == 0
    assert "Skipped 1" in out.getvalue() and "Test (LAT) two years" in out.getvalue()
    damaged = check(0, page=PAGE.replace("Late fee", "L\ufffdte fee"))
    assert damaged["meta"]["skipped"] == ["Table 2 row 1 (L\ufffdte fee test)"]
    check(6, page=PAGE.replace("test funding", "test fund\ufffdng"))
    # A blank label cannot excuse a known fee moving to the funded table.
    late = "<tr><td><p>Late fee test</p></td><td><p>$1.00</p></td></tr>"
    moved = PAGE.replace("Late fee test", "").replace("</tbody>", late + "</tbody>", 1)
    check(6, ["--search", "late fee"], moved)
    duplicate = PAGE.replace(late, late + late.replace("$1.00", "?"))
    check(6, page=duplicate)
    for old, new in (("two years", "three years"), ("<p>$10.01</p>", ""),
                     ("<p><br></p><p>$10.01", "<p>$10.01")):
        broken = PAGE.replace(old, new, 1)
        data = check(0, page=broken)
        assert len(data["results"]) == 7 and "LAT" in data["meta"]["skipped"][0]
        check(6, ["--search", "LAT"], broken)


def check_redirects():
    url = cli.URL
    reply = (b"page", "text/html")
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, canonical)):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, url.removesuffix("/") + "/maintenance")), \
            TestCase().assertRaisesRegex(ValueError, "Redirect"):
        cli.fetch_text(url)


if __name__ == "__main__":
    fee_answers()
    check_redirects()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
