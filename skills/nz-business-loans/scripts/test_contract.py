#!/usr/bin/env python3
"""Exercise S35, S36 and S51 workbook parsing without network access."""
import calendar
from xml.sax.saxutils import escape
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
TABLES = {m: json.loads((ROOT / f"tests/fixtures/s{n}.json").read_text())
          for m, n in [("size", 35), ("product", 36), ("quality", 51)]}


def book(metric, changes, cols="", extra=""):
    source, info, definitions = TABLES[metric]
    cells = source.copy()
    # Fill just the intervening month headers between the excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, max(int(k[1:]) for k in cells if k[0] == "A" and k[1:].isdigit())):
        y, m = divmod(start.month - 1 + row - 6, 12)
        year, month = start.year + y, m + 1
        day = date(year, month, calendar.monthrange(year, month)[1])
        cells["A" + str(row)] = str((day - date(1899, 12, 30)).days)
    cells.update(changes)
    strings, buffer = [], io.BytesIO()
    with cli.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<workbookPr/><sheets><sheet name="Data" r:id="rId3"/>'
                         '<sheet name="Table Description" r:id="rId4"/><sheet name="Series Definitions" r:id="rId5"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId3" Target="worksheets/sheet1.xml"/>'
                         '<rel Id="rId4" Target="worksheets/sheet2.xml"/><rel Id="rId5" Target="worksheets/sheet3.xml"/></rels>')
        for n, items in enumerate((cells, info, definitions), 1):
            entries = []
            for key, v in items.items():
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
                    continue
                if v is None:
                    continue
                try:
                    float(v)
                except ValueError:
                    entries.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(f"<si><t>{escape(v)}</t></si>")
                else:
                    entries.append(f'<c r="{key}"><v>{v}</v></c>')
            if n == 1:
                entries.append(extra)
            archive.writestr(f"xl/worksheets/sheet{n}.xml", "<worksheet>" + (cols if n == 1 else "") + "<sheetData><row>" + "".join(entries)
                             + "</row></sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026, final_url=None):
    out = io.StringIO()
    if body is None:
        body = book(args[0] if args[0] in TABLES else "size", changes or {})

    def reply(url, **kwargs):
        return body, "", url if final_url is None else final_url

    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.TABLES.get(cli.option(args[0]), cli.TABLES["size"])[1]
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    for extra in ('<c r="A125"/><c r="A125"><v>46356</v></c>',
                  '<c r="A125"><v>46356</v><v>46326</v></c>'):
        invoke("size", body=book("size", {"A125": None}, extra=extra), expected=6)

    invoke("Prōduct", "--page", "2", expected=2)
    invoke("Quālity", "--month", "2018-02", body=book("quality", {}), expected=2)
    pasted = invoke("Prōduct", "--group", "“SME–ōther”", "--month", "2026−11", body=book("product", {}))
    assert pasted["meta"]["metric"] == "product" and pasted["results"][2]["value"] == 7875
    assert {r["selection"] for r in pasted["results"]} == {"sme-other"}
    duplicate = invoke("size", body=book("size", {}, extra='<c r="C125"><v>9</v></c>'))
    assert duplicate["meta"]["missing_series"] == ["BSNA.MALA4.AR63"]
    assert duplicate["results"][1]["value"] is None and duplicate["results"][2]["value"] == 53012
    for extra in ('<c r="C125"/><c r="C125"><v>9</v></c>',
                  '<c r="C125"><v>9</v></c><c r="C125"/>',
                  '<c r="C125"><v>9</v><v>5</v></c>'):
        ambiguous = invoke("size", body=book("size", {"C125": None}, extra=extra))
        assert ambiguous["results"] == duplicate["results"]
        assert ambiguous["meta"]["missing_series"] == duplicate["meta"]["missing_series"]

    for metric, first, last, count in (("size", 140121, 2, 19), ("product", 140121, 2320, 20),
                                       ("quality", 140833, 456, 21)):
        data = invoke(metric)
        rows, meta = data["results"], data["meta"]
        assert meta["latest_data"] == "2026-12-23" and meta["latest_month"] == meta["month"] == "2026-11"
        assert meta["paging_complete"] and meta["total"] == meta["returned"] == count and not meta["partial"]
        assert rows[0]["value"] == first and rows[-1]["value"] == last
        for group in cli.GROUPS[metric]:
            assert invoke(metric, "--group", group)["results"] == [r for r in rows if r["selection"] == group]
        end = "110" if metric == "quality" else "125"
        for change in ({"C" + end: None}, {"C" + end: "#N/A"}, {"C" + end: "-1"}, {"C" + end: "not supplied"},
                       {"C5": None}, {"C1": "Elsewhere"}, {"C4": "%"}):
            result = invoke(metric, changes=change)
            assert result["meta"]["partial"] and result["meta"]["missing_series"] == [rows[1]["series"]]
            assert result["results"][1]["value"] is None and result["results"][2:] == rows[2:]
        cols = '<cols><col min="2" max="2" hidden="1"/></cols>'
        assert invoke(metric, body=book(metric, {}, cols))["meta"]["missing_series"] == [rows[0]["series"]]
        for change in ({"B5": "other"}, {"B5": rows[1]["series"]}, {"A17": None}, {"A" + end: None},
                       {"A6": "42734"}, {"A4": "Currency"}):
            invoke(metric, changes=change, expected=6)
        invoke(metric, year=2025, expected=6)
        assert "stale" in invoke(metric, year=2027)["meta"]["notice"]
        for args in (["--month", "2026-12"], ["--month", "2026-00"], ["--month", "bad"],
                     ["--group", "unknown"], ["--page", "2"]):
            invoke(metric, *args, expected=2)
    sme = invoke("size", "--group", "sme")["results"]
    assert [(r["value"], r["unit"]) for r in sme] == [(87109, "NZD million"), (8.3, "%")]
    assert "break-adjusted" in sme[1]["note"]
    assert invoke("size", changes={"S125": "-1.2"})["results"][-2]["value"] == -1.2
    assert invoke("size", "--month", "2016-12")["meta"]["missing_count"] == 2
    assert invoke("product", "--month", "2016-12")["results"][0]["value"] == 97158
    assert invoke("quality", "--month", "2018-03")["results"][0]["value"] == 104509
    assert invoke("quality", changes={"F110": "101"})["meta"]["missing_count"] == 1
    assert invoke("quality", changes={"F110": "0"})["results"][4]["value"] == 0
    assert invoke("quality", "--group", "sme")["results"][3]["value"] == 1058
    invoke("size", "--group", "total", changes={"B125": None}, expected=6)
    invoke("quality", "--group", "small", expected=2)
    invoke("quality", "--month", "2018-02", expected=2)
    invoke("quality", body=book("product", {}), expected=6)
    invoke("size", body=b"", expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke("size", body=broken.getvalue(), expected=6)
    invoke("size", body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke("size", final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke("size")["meta"]["workbook_url"]
    invoke("size", final_url=workbook + "?download=1")
    invoke("product", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("quality", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("quality", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
