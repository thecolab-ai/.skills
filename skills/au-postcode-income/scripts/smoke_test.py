#!/usr/bin/env python3
"""Check Table 8 against a trimmed three-postcode workbook and the live edition."""
import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli


def workbook(old=None, new=None):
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
             zip((1, 2, 7, 9, 10, 11), values["notes"], strict=True)}
    rows = {1: {"A": values["title"]}}
    for n, fields in enumerate([values["headers"], *values["rows"]], 2):
        rows[n] = dict(zip(cli.COLUMNS, fields, strict=True))
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", make_sheet(notes))
        sheet = make_sheet(rows)
        if old is not None:
            assert old in sheet
            sheet = sheet.replace(old, new, 1)
        archive.writestr("xl/worksheets/sheet2.xml", sheet)
        texts = "".join(f"<si><t>{escape(s)}</t></si>" for s in strings)
        archive.writestr("xl/sharedStrings.xml", "<sst>" + texts + "</sst>")
    return data.getvalue()


def check_fixtures():
    raw = workbook()
    with patch.object(cli, "COUNT", 3):
        records, notes = cli.parse(raw, "0800")
        assert records[-1]["median_aud"] == 63390 and records[-1]["state"] == "NT"
        assert len(records) == 12 and len(notes) == 4
        records, _ = cli.parse(raw, "6872")
        assert records[0]["individuals"] is None and records[-1]["individuals"] == 207
    return raw


def main():
    check_fixtures()
    print("[PASS] fixture leading zero and unknown values")
    result = cli.lookup(["2600"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 12
    assert result["results"][-1]["median_aud"] == 92327
    print("[PASS] live Table 8, 12 years for ACT postcode 2600")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
