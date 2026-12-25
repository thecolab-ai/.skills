#!/usr/bin/env python3
"""Offline checks for quarterly workbook structure, suppression and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import audit_skill
from smoke_test import BODY, INDEX, fixture, sample


def workbook(body):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<sheet name="Ethnicity" r:id="rId2"/></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels",
                         '<rels><rel Id="rId2" Target="worksheets/sheet2.xml"/></rels>')
        strings, rows = [], []
        for number, row in json.loads(body).items():
            cells = []
            for key, value in row.items():
                cells.append(f'<c r="{key}{number}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f'<si><t>{value}</t></si>')
            rows.append(f'<row r="{number}">' + "".join(cells) + "</row>")
        archive.writestr("xl/worksheets/sheet2.xml", "<sheet>" + "".join(rows) + "</sheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return out.getvalue()


def invoke(code, args=(), body=BODY, index=INDEX, error=None):
    out = io.StringIO()
    data = workbook(body) if body else b""
    with sample(), redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=index), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(data, None, None), side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    for area in ("Hawke’s Bay", "Hawke‘s Bay", "Hawkeʼs Bay"):
        assert cli.resolve(area, cli.DISTRICTS) == "Hawke's Bay"
    result = invoke(0)
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["results"][0]["eligible"] == 13920
    hidden, = invoke(0, ["--area", "auckland", "--months", "6", "--group", "Pacific"])["results"]
    assert hidden["suppressed"] and hidden["eligible"] is None and hidden["percent_fully_immunised"] is None
    assert invoke(0, ["--group", "Maori"])["results"][0]["fully_immunised"] == 1996
    damaged = json.loads(BODY)
    first = next(row for number, row in damaged.items() if int(number) >= 17)
    del first["AA"]
    intact = invoke(0, body=json.dumps(damaged))
    assert intact["warnings"] and intact["results"] == result["results"]
    partial = invoke(0, ["--group", cli.GROUPS[-1], "--area", first["B"]], json.dumps(damaged))
    assert partial["results"][0]["eligible"] is None and partial["results"][0]["suppressed"] is None
    for old, new in (("9274", "99999"), ("13920", "n/s")):
        assert invoke(0, body=BODY.replace(old, new))["warnings"]
    for old, new in (("09/10/2026", "01/01/2026"), ("09/10/2026", "01/01/2099"),
                     ("# Eligible", "Cases"), ("6 months", "24 months"),
                     ("Asian", "Other"), ("Auckland", "Central")):
        invoke(6, body=BODY.replace(old, new))
    for old, new in (("</html>", ""), ("2026", "2099"), ("to September", "to July"),
                     ("https://static", "https://other"), ("</html>", '<a rel="next"></a></html>'),
                     ("</html>", "<a href='?page=2'><span>Next</span></a></html>"),
                     ("</html>", "<p>Unable to load data</p></html>")):
        invoke(6, index=INDEX.replace(old, new))
    invoke(6, body="")
    for args in (["--page", "2"], ["--area", ""], ["--area", "Auck"], ["--group", "other"], ["--months", "5"]):
        invoke(2, args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
