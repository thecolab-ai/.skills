#!/usr/bin/env python3
"""Exercise listing, model identity and specification cells offline."""
import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import cli
from smoke_test import ROOT, LIST, TRIMMER, MODEL, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
    for arg in ("", "NO123", "a/b", "--page", "CG36DB"):
        invoke(arg, expected=2)
    for page in ("", LIST[:-12], LIST + "<link rel='next'>", LIST.replace("category-list", "new-list")):
        invoke(pages=[page], expected=6)
    for broken in (LIST.replace(MODEL, ""), LIST.replace("/ope/", "/bad/", 1)):
        doc = invoke(pages=[broken])
        assert doc["meta"]["partial"] and doc["meta"]["skipped_positions"] == [1]
        assert doc["meta"]["skipped_listings"][0]["name"] in (MODEL, "36V Cordless Line Trimmer")
        assert doc["results"][0]["model"] == "RB18DC(H4Z)"
        invoke(MODEL, pages=[broken], expected=6)
    for bad in (TRIMMER.replace(MODEL, "CG36DC(H4Z)"), TRIMMER.replace("Trimmer", "Blower"),
                TRIMMER.replace('notice">', 'notice">See notice'), TRIMMER[:-14]):
        invoke(MODEL, pages=[LIST, bad], expected=6)
    for bad in (TRIMMER.replace("122 minutes", "<s>122 minutes</s>"),
                TRIMMER.replace('rowspan="3"', 'rowspan="2"'), TRIMMER.replace("<td>Eco</td>", "")):
        doc = invoke(MODEL, pages=[LIST, bad])
        assert doc["meta"]["partial"] and doc["results"][0]["specifications"] is None
    for old, new in (("122 minutes", '<span style="display:none">60 minutes</span>122 minutes'),
                     ("<tr><td>Eco", '<tr style="text-decoration:line-through"><td>Eco'),
                     ("<table ", '<table style="text-decoration: line-through" '),
                     ("<table ", "<table hidden "), ("<tr>", "<tr aria-hidden='true'>"),
                     ("<td>Eco", '<td style="visibility: hidden">Eco'),
                     ("<td>Normal", '<td class="hidden">Normal')):
        doc = invoke(MODEL, pages=[LIST, TRIMMER.replace(old, new)])
        assert doc["meta"]["partial"] and doc["meta"]["warning"], doc["results"]
        assert doc["results"][0]["specifications"] is None
    cells = cli.table_rows('<tr><td>&nbsp;</td><td>Metal blade</td><td>255mm Ø</td></tr>'
                           '<tr><td colspan="2">Weight including battery</td><td>5.2kg</td></tr>')
    assert cells == [[None, "Metal blade", "255mm Ø"], ["Weight including battery", "5.2kg"]]
    page = TRIMMER.replace("</h2>", '<span class="a-ttl_txt f-mt5"><p>Skin only.</p></span></h2>')
    page = page.replace("<h3", "<p><strong>Includes:</strong></p><ul><li>Head</li><li>Guard</li></ul><h3")
    row = invoke("“CG36DB–H4Z”", pages=[LIST, page])["results"][0]
    assert row["model"] == MODEL and row["package"] == "Skin only."
    assert row["includes"] == ["Head", "Guard"]
    withdrawn = page.replace("Skin only.", "<del>Skin only.</del>")
    hidden = page.replace("<p><strong>Includes:", "<div hidden><p><strong>Includes:").replace(
        "</ul>", "</ul></div>")
    for changed, key in ((withdrawn, "package"), (hidden, "includes")):
        detail = invoke(MODEL, pages=[LIST, changed])["results"][0]
        assert detail[key] is None and detail["specifications"] == row["specifications"]
    overlapping = TRIMMER.replace("<td>Normal", '<td rowspan="2">Normal')
    assert invoke(MODEL, pages=[LIST, overlapping])["results"][0]["specifications"] is None
    with patch.object(cli, "fetch", side_effect=[LIST, page.replace("3.6kg", "")]), redirect_stdout(StringIO()) as out:
        assert cli.main([MODEL]) == 0
    assert "Skin only." in out.getvalue() and "Includes Head • Guard" in out.getvalue()
    assert "Skipped 1 specification" in out.getvalue() and "Weight" in out.getvalue()
    assert invoke("CG36DBH4Z")["results"][0]["model"] == MODEL
    assert invoke("CG36DB H4Z")["results"][0]["model"] == MODEL
    invoke("CG36DB–HRZ", expected=2)
    doc = invoke(MODEL, pages=[LIST, TRIMMER.replace("3.6kg", "")])
    assert doc["meta"]["partial"] and doc["meta"]["skipped_specification_count"] == 1
    assert doc["meta"]["skipped_specifications"] == [dict(position=4, name="Weight")]
    assert doc["results"][0]["specifications"][2][-1] == "122 minutes"
    doc = invoke(MODEL, pages=[LIST, TRIMMER.replace("39 minutes", "")])
    assert doc["meta"]["skipped_specifications"] == [dict(position=1, name="Run Time per charge* / Power")]
    assert doc["results"][0]["specifications"][0] == ["Run Time per charge*", "Normal", "70 minutes"]
    unnamed = invoke(pages=[LIST.replace('class="category-name"', 'class="unknown"', 1)])
    assert unnamed["meta"]["skipped_listings"] == [dict(position=1, name=MODEL)]
    invoke(pages=[cli.nzfetch.Blocked("403")], expected=4)
    invoke(MODEL, pages=[LIST, cli.nzfetch.FetchError("timeout")], expected=5)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="20")], expected=4)
    assert limited["error"]["retry_after"] == "20"


def check_empty():
    import re
    empty = re.sub("<a .*?</a>", "", LIST, flags=re.S)
    invoke(pages=[empty], expected=6)
    invoke(pages=[LIST.replace("<a ", "<article ")], expected=6)


def check_redirects():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(LIST.encode(), "", cli.INDEX.rstrip("/"))):
        assert len(cli.lookup([])["results"]) == 2
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(LIST.encode(), "", cli.BASE)):
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
