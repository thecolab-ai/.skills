#!/usr/bin/env python3
"""Check Table 15A against a trimmed occupation workbook and the live edition."""
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

import cli


def workbook(old=None, new=None, omit=None, swapped=False):
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    values = json.loads(path.read_text(encoding="utf-8"))
    strings = []

    def make_sheet(rows):
        xml = "<worksheet><sheetData>"
        for n, fields in rows.items():
            xml += f'<row r="{n}">'
            for col, value in fields.items():
                if value.isdecimal():
                    xml += f'<c r="{col}{n}"><v>{value}</v></c>'
                else:
                    strings.append(value)
                    xml += f'<c r="{col}{n}" t="s"><v>{len(strings)-1}</v></c>'
            xml += "</row>"
        return xml + "</sheetData></worksheet>"

    notes = {n: {"A" if n < 3 else "B": value} for n, value in
             zip((1, 2, 7, 9, 11, 12, 13), values["notes"], strict=True)}
    rows = {1: {"A": values["title"]}}
    if swapped:
        values["headers"][6:8] = reversed(values["headers"][6:8])
    if omit is not None:
        values["rows"].pop(omit)
    for n, fields in enumerate([values["headers"], *values["rows"]], 2):
        rows[n] = dict(zip(cli.COLUMNS, fields, strict=True))
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", make_sheet(notes))
        sheet = make_sheet(rows).replace("<sheetData>", f'<dimension ref="A1:J{len(rows)}"/><sheetData>')
        if old is not None:
            assert old in sheet
            sheet = sheet.replace(old, new, 1)
        archive.writestr("xl/worksheets/sheet2.xml", sheet)
        texts = "".join(f"<si><t>{escape(s)}</t></si>" for s in strings)
        archive.writestr("xl/sharedStrings.xml", "<sst>" + texts + "</sst>")
    return data.getvalue()


def check_fixtures():
    raw = workbook()
    groups = cli.parse(raw)
    assert len(groups) == 4
    assert groups["261313"]["Total"]["salary_or_wages"]["median_aud"] == "132758.00"
    assert groups["331212"]["Female"]["individuals"] == 487
    return raw


def main():
    check_fixtures()
    print("[PASS] fixture four occupations and salary columns")
    data = cli.lookup(["261313", "--sex", "female"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["individuals"] == 17642 and row["salary_or_wages"]["median_aud"] == "117052.00"
    print("[PASS] live Table 15A code 261313 female")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
