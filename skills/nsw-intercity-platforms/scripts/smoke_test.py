#!/usr/bin/env python3
"""Exercise all published alignments and verify a live station record."""
import argparse
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/platforms.json"


def workbook(rows):
    out = io.BytesIO()
    strings, xml = [], []
    for i, row in enumerate(rows, 1):
        cells = []
        for column, value in zip("ABCDEFGHIJ", row):
            ref = f"{column}{i}"
            if value.isdigit():
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f"<si><t>{escape(value)}</t></si>")
        xml.append(f'<row r="{i}">' + "".join(cells) + "</row>")
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Sheet"/></sheets></workbook>')
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet><dimension ref="A1:J{len(rows)}"/>'
                         "<sheetData>" + "".join(xml) + "</sheetData></worksheet>")
    return out.getvalue()


def fixtures():
    raw = workbook(json.loads(SAMPLE.read_text()))
    for station, align in [("Wondabyne", "Rear"), ("Sandgate", "Middle"), ("High Street", "Front")]:
        args = argparse.Namespace(station=station, platform="1", set_type=None, cars=4)
        row, = cli.select(raw, args, {})["results"]
        assert row["platform_alignment"] == align
        print("[PASS] fixture", station, align)


if __name__ == "__main__":
    fixtures()
    result = cli.run(["Wondabyne", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["returned"] == len(result["results"]) > 0
    print("[PASS] live Wondabyne", result["meta"]["latest_data"], result["meta"]["returned"])
