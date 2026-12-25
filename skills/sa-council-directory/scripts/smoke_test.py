#!/usr/bin/env python3
"""Check published locality and contact shapes, then one live workbook."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli

LINKS = ('<html><a href="https://www.lga.sa.gov.au/__data/assets/excel_doc/0035/650879/All-Council-Database-as-at-24-November-2026.xlsx">Contacts</a>'
         '<a href="https://www.lga.sa.gov.au/__data/assets/excel_doc/0016/1212901/List-of-Councils-by-Suburb-Locality-as-at-1-July-2026.xlsx">Places</a></html>')


def workbook(rows, title):
    strings = []
    cells = []
    for index, row in enumerate(rows, 1):
        cells.append("<row>")
        for key, value in row.items():
            cells.append(f'<c r="{key}{index}" t="s"><v>{len(strings)}</v></c>')
            strings.append(f"<si><t>{escape(value)}</t></si>")
        cells.append("</row>")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/'
                         'officeDocument/2006/relationships"><sheets>'
                         f'<sheet name="{title}" r:id="a"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="a" '
                         'Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData>" + "".join(cells)
                         + "</sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return out.getvalue(), "", ""


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://" + cli.HOST)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    places = sample["places"]
    contacts = [cli.HEADERS, *sample["contacts"]]
    query = ("--locality", "Woodside")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep") as pause, \
            patch.dict(cli.COUNTS, places=9, contacts=4), patch.object(cli.nzfetch, "fetch_text") as page, \
            patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--locality", " "), (*query, "--council", "Adelaide"), (*query, "--page", "2")):
            assert run(*args)[0] == 2
        page.assert_not_called()
        page.return_value = LINKS
        fetch.return_value = workbook(places, "Full list")
        code, result = run(*query)
        pause.assert_called_once_with(20)
        assert code == 0 and result["meta"]["latest_data"] == "2026-07-01"
        assert [x["council_entry"] for x in result["results"]] == ["Adelaide Hills Council",
                                                                    "Mount Barker District Council"]
        assert run("--locality", "Yunta")[1]["results"][0]["council_entry"] == "Out Of Council"
        assert run("--locality", "Prospect")[1]["results"][0]["council_entry"] == "City of Prospect & City Of Port Adelaide Enfield"
        assert run("--locality", "wood")[0] == 2
        fetch.return_value = workbook(contacts, "Sheet1")
        code, result = run("--council", "Adelaide")
        assert code == 0 and result["meta"]["latest_data"] == "2026-11-24" and result["meta"]["total_count"] == 3
        assert result["results"][0]["switchboard"] == "08 8408 0400"
        assert run("--council", "Mitcham")[1]["results"][0]["switchboard"] == "1300 133 466"
        assert run("--council", "Unknown")[0] == 2
        assert cli.contact(dict(contacts[1], T="not.general@example.invalid", L="0872"))["general_emails"] is None
        for bad in (workbook(places[:-1], "Full list"), workbook(places, "Changed"), (b"", "", "")):
            fetch.return_value = bad
            assert run(*query)[0] == 6
        fetch.return_value = workbook([dict(cli.HEADERS, Q="Changed"), *contacts[1:]], "Sheet1")
        assert run("--council", "Adelaide")[0] == 6
        for page.return_value in ("", LINKS.replace("July-2026", "July-2028")):
            assert run(*query)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad response"), 6)):
            page.side_effect = error
            assert run(*query)[0] == expected
        page.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture locality coverage, general contacts, dates and workbook failures")
    code, result = run("--locality", "Yunta")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["results"][0]["locality"] == "Yunta"
    print("[PASS] live Yunta", result["results"][0]["council_entry"])


if __name__ == "__main__":
    main()
