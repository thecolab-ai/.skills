#!/usr/bin/env python3
"""Check side-by-side bands and one live release."""
from datetime import date
import io
from pathlib import Path
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text(encoding="utf-8")
TABLE = (FIXTURES / "table.xml").read_text(encoding="utf-8")
LABELS = ["individuals with wage or salary income:  Year ended 31 March", "wage income",
          "Number of individuals", "Wage/salary income ($M)", "$1      -   $1,000",
          "Over $1,000", "Total", "$1 - $20,000", "$20,000 - $21,000", "Over $21,000"]


def book(table=TABLE):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        out.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                     '<sheets><sheet/><sheet/><sheet name="Tables - wage and salary" r:id="rId3"/></sheets></workbook>')
        out.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId3" '
                     'Target="worksheets/sheet3.xml"/></Relationships>')
        out.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{s}</t></si>" for s in LABELS) + "</sst>")
        out.writestr("xl/worksheets/sheet3.xml", table)
    return buffer.getvalue()


def fixtures():
    _, updated, end = cli.release(PAGE, date(2026, 12, 1))
    assert updated == date(2026, 8, 26) and end == date(2026, 3, 31)
    table = cli.workbook(book())
    years = cli.columns(table, date(2002, 3, 31))
    rows, total, skipped, warnings, boundaries = cli.bands(table, *years[2002])
    assert len(rows) == 3 and not skipped and not warnings and boundaries == [20000]
    assert rows[-1]["band"] == "Over $21,000" and total["individuals"] == 375
    assert cli.bands(table, *years[2001])[0][0]["individuals"] == 161790


def main():
    fixtures()
    print("[PASS] fixture year blocks, repeated boundary and totals")
    result = cli.lookup(["--json"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    meta = result["meta"]
    assert meta["published_total"] and not meta["skipped"], meta["skipped"]
    print("[PASS] live March year", meta["year_ended"], "bands", meta["total"], meta["warnings"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
