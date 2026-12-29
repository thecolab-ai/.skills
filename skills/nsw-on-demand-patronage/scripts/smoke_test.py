#!/usr/bin/env python3
"""Exercise the contract join offline and fetch the newest live reports."""
import argparse
import csv
import io
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
TRIPS = (ROOT / "trips.csv").read_bytes()
NAMES = (ROOT / "names.csv").read_text()


def workbook(text=NAMES, *, explicit_rows=True):
    strings, rows = [], []
    for i, row in enumerate(csv.reader(io.StringIO(text)), 1):
        if not row:
            continue
        cells = []
        for col, value in zip("ABC", row):
            cells.append(f'<c r="{col}{i}" t="s"><v>{len(strings)}</v></c>')
            strings.append(f"<si><t>{escape(value)}</t></si>")
        ref = f' r="{i}"' if explicit_rows else ""
        rows.append(f'<row{ref}>{"".join(cells)}</row>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData>" + "".join(rows)
                         + "</sheetData></worksheet>")
    return data.getvalue()


def fixtures():
    args = argparse.Namespace(month=None, contract="R12", name=None)
    result = cli.parse(TRIPS, cli.names(workbook()), args, {})
    row, = result["results"]
    assert row["contract"] == "r12" and row["successful_trips"] == 433
    assert "Holbrook" in row["updated_name"] and result["meta"]["total"] == 3
    print("[PASS] fixture lookup and mapping")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    meta = result["meta"]
    assert meta["returned"] == meta["total"] == len(result["results"]) > 0
    print("[PASS] live", meta["month"], meta["total"], "of", meta["csv_rows"])
