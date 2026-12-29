#!/usr/bin/env python3
"""Check workbook layout and percentage display without bundling insurer data."""
import io
import json
from pathlib import Path
import zipfile

import cli


def workbook(old=None, new=None, *, first_name="Demo 2"):
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    values = json.loads(sample.read_text())
    strings = []
    rows = []

    def add(n, fields):
        cells = []
        for col, value in fields.items():
            ref = f"{col}{n}"
            if value is None:
                continue
            if ref == "AH2":
                cells.append(values["percentage_cell"])
            elif isinstance(value, tuple):
                cells.append(f'<c r="{ref}" s="27"><v>{value[0]}</v></c>')
            else:
                strings.append(value)
                cells.append(f'<c r="{ref}" s="27" t="s"><v>{len(strings)-1}</v></c>')
        rows.append(f'<row r="{n}">' + "".join(cells) + "</row>")

    add(1, dict(zip(cli.COLUMNS, values["headers"] + list(cli.YEARS), strict=True)))
    changes = {col: ("0",) for col in cli.COLUMNS[4:]}
    for i in range(2, 37):
        name = (first_name if i == 2 else f"Demo {i}") + {2: "*", 3: "**"}.get(i, "")
        add(i, dict(changes, A=(str(i-1),), B=name, C="Open", D="For-profit", AH=values["missing"]))
    add(37, dict(changes, B=values["industry"], AH=("-1E-4",)))
    add(38, {})
    add(39, {"B": "* Trading as Sample A"})
    add(40, {"B": "** Trading as Sample B", "AH": values["end"]})
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        sheet = "<worksheet><sheetData>" + "".join(rows) + "</sheetData></worksheet>"
        if old is not None:
            assert old in sheet
            sheet = sheet.replace(old, new, 1)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
        styles = '<xf numFmtId="0"/>' * 27 + f'<xf numFmtId="{values["number_format"]}"/>'
        archive.writestr("xl/styles.xml", "<styleSheet><cellXfs>" + styles + "</cellXfs></styleSheet>")
    return data.getvalue()


def check_fixtures():
    raw = workbook()
    rows, average = cli.parse(raw, "2026")
    assert len(rows) == 35 and average == "-0.01%"
    assert rows[0]["premium_change"] == "5.12%" and rows[0]["trading_as"] == "Sample A"
    assert rows[1]["premium_change"] is None and rows[1]["source_marker"] == "-"
    return raw


def main():
    check_fixtures()
    print("[PASS] fixture negative, missing and numeric results")
    result = cli.lookup(["2026"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) + result["meta"]["skipped_count"] == result["meta"]["total"] == 35
    assert any(r["premium_change"] for r in result["results"])
    print("[PASS] live 2026 insurer rows and industry average")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
