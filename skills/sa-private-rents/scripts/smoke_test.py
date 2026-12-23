#!/usr/bin/env python3
"""Check split postcode rows and a live regional suburb."""
import io
import json
import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/postcode.json").read_text())
END = date(2026, 6, 30)


def workbook(records):
    strings, rows = [], []
    for i, record in zip([8, 9, 10, *range(14, 14 + len(records) - 3)], records):
        cells = []
        for col, value in record.items():
            strings.append(f"<si><t>{escape(value)}</t></si>")
            cells.append(f'<c r="{col}{i}" t="s"><v>{len(strings)-1}</v></c>')
        rows.append(f'<row r="{i}">{"".join(cells)}</row>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet2.xml", "<worksheet>" + "".join(rows) + "</worksheet>")
    return data.getvalue()


def fixtures():
    results, total = cli.parse(workbook(SAMPLE["rows"]), END, "5118")
    assert total == 2 and [r["area"] for r in results] == ["Metro", "Country"]
    metro, country = (r["figures"] for r in results)
    assert metro[7] == dict(dwelling="Houses", bedrooms="3 bedrooms", bonds=60, median_aud_per_week=560)
    assert country[7]["bonds"] == "*" and country[7]["median_aud_per_week"] == 620
    assert country[0]["bonds"] is country[0]["median_aud_per_week"] is None
    assert country[-1]["median_aud_per_week"] == 692.5


def main():
    fixtures()
    print("[PASS] fixture 5118 split rows, suppression and blanks")
    data = cli.lookup(["Mount Gambier", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["area"] == "Country" and row["figures"][-1]["median_aud_per_week"] > 0
    print("[PASS] live Mount Gambier", data["meta"]["latest_data"], row["figures"][-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
