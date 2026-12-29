#!/usr/bin/env python3
"""Offline fare, cash exception, completeness and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/fares.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main(["tauranga", *args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


@patch.dict(cli.SERVICES, tauranga=[cli.SERVICES["tauranga"][-1]])
def check_fixture():
    code, data = invoke(PAGE, "--service", "Waihi")
    assert code == 0 and data["meta"]["partial"] and data["meta"]["effective_date"] is None
    assert data["meta"]["total"] == len(data["results"]) == 5
    cash = data["results"][0]["tables"][0]
    assert cash["heading"] == "Cash" and "cannot" in cash["context"]
    assert cash["rows"] == [["Waihī to Katikati", "$5.00"]]
    assert not data["results"][-1]["tables"] and "after 9am" in data["results"][-1]["trailing_note"]
    assert invoke(PAGE, "--passenger", "adult")[1]["results"] == data["results"][:1]
    duplicate = '<section><h3>Waihī Beach Town Connector fares</h3><accordion-item title="Adult">Current From 20 July</accordion-item></section>'
    assert invoke(duplicate + PAGE)[1]["meta"]["excluded_comparisons"] == ["Waihī Beach Town Connector fares"]
    for args in (("--service", " "), ("--service", "absent"), ("--passenger", "parents")):
        assert invoke(PAGE, *args)[0] == 2
    for old in ("</html>", "Youth", "$5.00", "Cash", "after 9am", "2027", "</accordion-item>", "</td><td>"):
        assert invoke(PAGE.replace(old, "", 1))[0] == 6, old
    for bad in ("", PAGE + '<a rel="next">Next</a>', PAGE + "<link href='?p=2' rel=next>",
                PAGE + '<a href="?p=2"><span>Next</span></a>', PAGE.replace("$5.00", "5.00")):
        assert invoke(bad)[0] == 6
    matrix = ("<tr><td></td><td>A</td><td>B</td></tr><tr><td>A</td><td>-</td><td>$1</td></tr>"
              "<tr><td>B</td><td>$1</td><td>N/A</td></tr>")
    assert cli.table_rows(matrix, ("X", 3, 3), "adult", "Cash")[1] == ["A", "-", "$1"]
    youth = """<h5>Bee Card</h5><table><tr><td></td><td>Peak</td><td>Other</td></tr>
        <tr><td>Urban</td><td>Free</td><td>$1.90</td></tr>
        <tr><td>Daysaver</td><td colspan="2">$6.40</td></tr></table>
        school term except routes 80 and 81<h5>Cash</h5><table>
        <tr><td>Urban</td><td>$2.30</td></tr><tr><td>Daysaver</td><td>$6.40</td></tr></table>"""
    service = ("Tauranga urban and school bus fares", 8, None)
    tables, _ = cli.panel(youth, service, "youth")
    assert tables[0]["rows"][-1] == ["Daysaver", "$6.40", "$6.40"]
    for old in ('colspan="2"', "school term", "except routes 80 and 81", "Peak", "$1.90"):
        try:
            cli.panel(youth.replace(old, ""), service, "youth")
        except ValueError:
            continue
        raise AssertionError(old)
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
