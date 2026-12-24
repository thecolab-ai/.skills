#!/usr/bin/env python3
"""Check reduced workbook records and read a live vehicle sheet."""
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import cli

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rows.json").read_text(encoding="utf-8"))
ARGS = ["japan", "sample", "Car", "2022"]
PAGE = f'<a href="/resources/pdf/Reference-File-of-Vehicles-{cli.nztime.now():%Y%m%d}.xlsx">'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def workbook(rows=ROWS, extent="A1:W5"):
    strings, xml = [], []
    for num, row in enumerate(rows, 1):
        xml.append(f'<row r="{num}">')
        for col, value in row.items():
            kind = "n"
            if isinstance(value, str):
                kind = "s"
                if value not in strings:
                    strings.append(value)
                value = strings.index(value)
            xml.append(f'<c r="{col}{num}" t="{kind}"><v>{value}</v></c>')
        xml.append("</row>")
    body = BytesIO()
    with ZipFile(body, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns:r="{REL}"><sheets><sheet name="Japan" '
                         'r:id="rId3"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId3" '
                         'Target="worksheets/sheet3.xml"/></Relationships>')
        archive.writestr("xl/sharedStrings.xml", f'<sst uniqueCount="{len(strings)}">' +
                         "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet3.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/'
                         f'spreadsheetml/2006/main"><dimension ref="{extent}"/><sheetData>{"".join(xml)}'
                         f'</sheetData><autoFilter ref="{extent}"/></worksheet>')
    return body.getvalue()


def fixtures():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(workbook(), "", "")):
        data = cli.read(ARGS)
    assert data["meta"]["total"] == 4 and data["meta"]["matched"] == 3
    electric, petrol = data["results"]
    assert electric["records"] == 2 and electric["co2_3pwltp_g_per_km"] == 0
    assert petrol["records"] == 1 and petrol["co2_3pwltp_g_per_km"] == 123
    assert petrol["engine_cc"] == 1398 and petrol["test_cycle"] == "NEDC"


def main():
    fixtures()
    print("[PASS] fixture vehicle data and groups")
    page = cli.PAGE
    try:
        text = cli.nzfetch.fetch_text(page, allowed_hosts={cli.HOST}, timeout=12, max_bytes=200_000)
        link, date = cli.reference(text, cli.nztime.now().date())
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
        return 0
    assert link.endswith(".xlsx") and date
    print("[PASS] live reference file link", date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
