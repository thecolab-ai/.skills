#!/usr/bin/env python3
"""Check NSW statewide tables and suppression markers."""
import io
import json
import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FILES / "links.html").read_text()
SAMPLES = {k: json.loads((FILES / f"{k}.json").read_text()) for k in ("rent", "sales")}
TODAY = date(2026, 12, 23)


def workbook(kind, records):
    strings, rows = [], []
    start = 9 if kind == "rent" else 7
    for i, record in zip([1, 2, 3, *range(start, start + len(records) - 3)], records):
        cells = []
        for col, value in record.items():
            strings.append(f"<si><t>{escape(value)}</t></si>")
            cells.append(f'<c r="{col}{i}" t="s"><v>{len(strings)-1}</v></c>')
        rows.append(f'<row r="{i}">{"".join(cells)}</row>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet2.xml", '<worksheet xmlns="urn:spreadsheet">' + "".join(rows) + "</worksheet>")
    return data.getvalue()


def fixtures():
    for kind, median, count in (("rent", 670, 2009), ("sales", 988, 804)):
        _, _, end, _ = cli.release(PAGE, kind, TODAY)
        data, total = cli.parse(workbook(kind, SAMPLES[kind]), kind, end, "newcastle")
        assert total == 4 and len(data) == 3
        assert data[0]["median"] == median and data[0]["count"] == count
        if kind == "rent":
            assert data[1]["median"] is None and data[1]["count"] == "-"
            assert data[2]["median"] == 740 and data[2]["bedrooms"] == "3 Bedrooms"


def main():
    fixtures()
    print("[PASS] fixture rent, sales and suppression")
    data = cli.lookup(["sales", "Albury", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["lga_count"] > 100 and data["meta"]["complete"]
    assert any(r["dwelling_type"] == "Total" and r["median"] for r in data["results"])
    print("[PASS] live Albury sales", data["meta"]["latest_data"], data["results"][0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
