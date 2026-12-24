#!/usr/bin/env python3
"""Offline IQP response and error checks."""
from contextlib import redirect_stdout
import io
import json
import re
from unittest.mock import patch

import cli
from smoke_test import ROOT, LIST, RECORD, fixtures
from contract_test import run_contract_test

AREA = ["--area", "Example"]
NUMBER = ["--number", "990001"]


def check(code, args=AREA, page=LIST):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixtures()
    assert len(check(0, ["--systems"])["results"]) == 2
    data = check(0, AREA + ["--system", "SI009"], RECORD)
    assert data["meta"]["filter_label"].endswith("Inspection Only")
    assert data["meta"]["source_url"].endswith("?Area=Example&Systems=SI009")
    filtered = AREA + ["--system", "SI007"]
    intro = '<div id="content"><p>Use the form below to search our IQP register.</p>'
    form = "<html>" + intro + LIST[LIST.index('<div id="iqp-search-form"'):].replace(
        "</html>", '<input type="text" name="IqpNumber" value="990001"></div></html>')
    blank_table = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", LIST, count=1, flags=re.S)
    for args, page in ((filtered, form), (NUMBER, form), (AREA, blank_table)):
        empty = check(0, args, page)
        assert empty["results"] == [] and "Registration unknown" in empty["meta"]["note"]
    check(6, AREA, blank_table.replace("IQP&nbsp;#", "No."))
    nexts = ("<a class='next' href='?start=20'>&rarr;</a>", '<a href="?start=20"><span>Next</span></a>')
    for args, page in ((filtered, form), (NUMBER, form), (AREA, blank_table), (AREA, LIST), (NUMBER, RECORD)):
        for link in nexts:
            check(6, args, page.replace("</html>", link + "</html>"))
    for args, page in ((filtered, form), (NUMBER, form), (AREA, blank_table)):
        for bad in ("<p>Register unavailable</p>", "</tr>", "<div>"):
            check(6, args, page.replace('<div id="iqp-search-form">', bad + '<div id="iqp-search-form">'))
    for bad in ("<p>990001 Example, A</p>", "<!--", "<p hidden>"):
        check(6, NUMBER, form.replace("<p>Use", bad + "Use") if bad != "<p>990001 Example, A</p>" else
              form.replace("<p>Use", bad + "<p>Use"))
    check(6, NUMBER, form.replace('value="990001"', 'value=""'))
    check(6, NUMBER, form.replace('value="990001"', 'value="990002"'))
    with patch.object(cli.nzfetch, "fetch_text", return_value=form) as fetch, redirect_stdout(io.StringIO()):
        cli.main(NUMBER)
        assert fetch.call_args.kwargs["same_page"] is True
        fetch.side_effect = cli.nzfetch.WrongPage("query dropped")
        assert cli.main([*NUMBER, "--json"]) == 6
    check(6, AREA, form)
    check(6, filtered, LIST.replace("iqp-results", "new-results"))
    check(6, filtered, form.replace("</html>", ""))
    check(2, AREA + ["--system", "SI999"])
    check(6, AREA + ["--system", "SI007"], LIST)
    check(6, ["--systems"], LIST.replace("SI009", "SI007"))
    assert data["meta"]["rows_on_page"] == 1 and data["meta"]["returned"] == 1
    assert data["meta"]["reported_total"] is None and data["meta"]["coverage"] == "unknown"
    assert check(0, ["--areas"])["results"] == [{"area": "Example"}]
    assert check(0, NUMBER, RECORD)["results"] == check(0, AREA, RECORD)["results"]
    for args in ([], ["--area", ""], ["--area", "Unknown"], ["--number", "-1"],
                 AREA + ["--system", "SS2"], AREA + ["--page", "2"], NUMBER + ["--system", "P"]):
        check(2, args)
    single = RECORD.replace('class="iqp-record"', "class='iqp-record'")
    assert check(0, NUMBER, single)["results"] == data["results"]
    assert check(0, AREA, single)["results"] == data["results"]
    check(6, NUMBER, RECORD.replace("iqp-record", "new-record"))
    check(6, NUMBER, LIST)
    check(6, NUMBER, '<html><div id="iqp-search-form"></div></html>')
    for link in ("<link rel=next href='?start=20'>", "<a href='?start=20' REL = 'alternate NeXt'>More</a>"):
        check(6, NUMBER, RECORD.replace("</html>", link + "</html>"))
    check(0, NUMBER, RECORD.replace("</html>", '<link rel="nextdoor"></html>'))
    for old, new in (("</html>", ""), ("IQP&nbsp;#", "No."), ("990002", "990001"),
                     ("<td>EXAMPLE", "<td>Elsewhere"), ("IqpNumber=990002", "IqpNumber=23"),
                     ("</tr>", ""), ("SS15.A", ""), ("</html>", '<a rel="next"></a></html>')):
        check(6, page=LIST.replace(old, new))
    for old in ("IQP 990001", "Systems", "Company", "Description", "Test description", "</table>"):
        check(6, NUMBER, RECORD.replace(old, ""))
    check(6, AREA, RECORD.replace("<td>Example", "<td>Elsewhere"))
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(ROOT))
