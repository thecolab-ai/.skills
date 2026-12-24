#!/usr/bin/env python3
"""Check a trimmed August sheet and a published month."""
import io
import json
import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def archive(sample):
    root = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    strings, rows = [], []
    items = [{"A": "Active "}, dict(zip("ABCDEFGHIJK", sample["headers"])), *sample["rows"]]
    for index, row in enumerate(items, 1):
        cells = []
        for col, value in row.items():
            strings.append(f"<si><t>{escape(value)}</t></si>")
            cells.append(f'<c r="{col}{index}" t="s"><v>{len(strings)-1}</v></c>')
        rows.append(f'<row r="{index}">{"".join(cells)}</row>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as book:
        book.writestr("xl/workbook.xml", f'<workbook {root}><sheets><sheet name="Active Bonds"/>'
                      '<sheet name="Closed Bonds"/></sheets></workbook>')
        book.writestr("xl/sharedStrings.xml", f'<sst {root}>{"".join(strings)}</sst>')
        book.writestr("xl/worksheets/sheet1.xml", f'<worksheet {root}><sheetData>{"".join(rows)}</sheetData></worksheet>')
    return data.getvalue()


def fixtures():
    count, results, conflicts = cli.parse(archive(SAMPLE), date(2026, 8, 1), "south hobart")
    assert not conflicts and count == 3 and [r["weekly_rent_aud"] for r in results] == [660, 350]
    assert results[1]["bond_aud"] == 1400 and results[0]["dwelling"] == "Separate House"


def main():
    fixtures()
    print("[PASS] fixture case variants and weekly rents")
    data = cli.lookup(["2026-07", "7000", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["results"] and all(r["postcode"] == "7000" for r in data["results"])
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["total"], "records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
