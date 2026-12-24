#!/usr/bin/env python3
"""Exercise IRD workbook parsing without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def book(freq, changes=None):
    amounts, counts = json.loads((ROOT / f"tests/fixtures/{freq}.json").read_text())
    _, a, b = cli.BOOKS[freq]
    if freq == "monthly":
        # Synthetic middle rows bridge the two real observations.
        for i in range(1, 123):
            y, m = divmod(7 + i, 12)
            stamp = str((date(2016 + y, m + 1, 1) - date(1899, 12, 30)).days)
            for sheet, start in ((amounts, 15), (counts, 19)):
                sheet["A" + str(start + i)] = stamp
                for c in "BCD":
                    sheet[c + str(start + i)] = "0"
    for tab, key, value in changes or []:
        (amounts if tab == "amount" else counts)[key] = value
    strings, buffer = [], io.BytesIO()
    with cli.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         f'<workbookPr/><sheets><sheet name="{a}" r:id="rId3"/>'
                         f'<sheet name="{b}" r:id="rId4"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId3" Target="worksheets/sheet1.xml"/>'
                         '<rel Id="rId4" Target="worksheets/sheet2.xml"/></rels>')
        for n, items in enumerate((amounts, counts), 1):
            entries = []
            for key, v in items.items():
                if v is None:
                    continue
                try:
                    float(v)
                except ValueError:
                    entries.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(f"<si><t>{v}</t></si>")
                else:
                    entries.append(f'<c r="{key}"><v>{v}</v></c>')
            archive.writestr(f"xl/worksheets/sheet{n}.xml", "<worksheet><sheetData><row>" + "".join(entries)
                             + "</row></sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026):
    out = io.StringIO()
    if body is None:
        body = book("annual" if "--year" in args else "monthly", changes)
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", ""), side_effect=failure):
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-11" and meta["period"] == "2026-11" and not meta["partial"]
    assert meta["paging_complete"] and meta["returned"] == meta["total"] == 3
    hardship, home, total = data["results"]
    assert hardship["members"] == 5890 and hardship["amount"] == "50.29809539"
    assert home["members"] == 4220 and home["amount"] == "199.19001226" and home["unit"] == "NZD million"
    assert total["members"] == 10100 and total["amount"] == "249.48810765"
    assert invoke("--month", "2016-08")["results"][0]["members"] == 1150
    annual = invoke("--year", "latest")
    assert annual["meta"]["partial"] and annual["meta"]["period"] == "2026"
    assert annual["results"][2]["members"] is None and annual["results"][2]["amount"] == "2810516900"
    assert annual["results"][1]["members"] == 50470 and annual["results"][1]["unit"] == "NZD"
    assert invoke("--year", "2012")["results"][0]["amount"] == "22937400"
    for args in (["--year", "2011"], ["--year", "2027"], ["--month", "2016-07"], ["--month", "2026-13"],
                 ["--year", "2025", "--month", "2025-01"], ["--page", "2"]):
        invoke(*args, expected=2)
    for year in (2025, 2027):
        invoke(year=year, expected=6)
        invoke("--year", "latest", year=year, expected=6)
    invoke("--month", "2016-08", changes=[("count", "B19", "-10")], expected=6)
    for change in (("amount", "B13", "NZD"), ("count", "C18", "Total"), ("amount", "A138", "45999"),
                   ("amount", "C138", None), ("count", "D142", "10101"),
                   ("amount", "D138", "NaN")):
        invoke(changes=[change], expected=6)
    for change in (("count", "A6", "Total"), ("count", "P3", None), ("amount", "A11", "nearest $1"),
                   ("amount", "P5", "5001")):
        invoke("--year", "2026", changes=[change], expected=6)
    invoke(body=b"", expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
