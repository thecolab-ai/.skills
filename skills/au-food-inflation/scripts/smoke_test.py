#!/usr/bin/env python3
"""Exercise the workbook parser before a bounded live download."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = """<meta name="dcterms.temporal" content="October 2026" />
<div>Released</div><div class="field__item"> 25/11/2026</div>
<span>Next Release 6/01/2027<br></span>
<a href="/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/oct-2026/640103.xlsx"
aria-label="Download - TABLE 3. CPI: Group, Sub-group and Expenditure Class, Weighted Average of Eight Capital Cities"></a>
</html>"""


def sample():
    return json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/oct-2026.json").read_text())


def workbook(sheets):
    out = cli.BytesIO()
    strings = cli.ET.Element("sst")
    with cli.zipfile.ZipFile(out, "w") as archive:
        for i, rows in enumerate(sheets, 2):
            sheet = cli.ET.Element("worksheet")
            data = cli.ET.SubElement(sheet, "sheetData")
            for number, fields in rows.items():
                row = cli.ET.SubElement(data, "row", r=number)
                for key, value in fields.items():
                    cell = cli.ET.SubElement(row, "c", r=key)
                    if number in ("1", "2", "3", "4", "5", "10"):
                        cell.set("t", "s")
                        cli.ET.SubElement(strings, "si").text = value
                        value = str(len(strings) - 1)
                    cli.ET.SubElement(cell, "v").text = value
            archive.writestr(f"xl/worksheets/sheet{i}.xml", cli.ET.tostring(sheet))
        archive.writestr("xl/sharedStrings.xml", cli.ET.tostring(strings))
    return out.getvalue()


def invoke(args, raw, page=PAGE):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", "")):
        clock.now.return_value = cli.datetime(2026, 12, 1)
        return cli.lookup(args)


def check_fixture():
    raw = workbook(sample())
    data = invoke(["--json"], raw)
    assert data["meta"]["latest_data"] == "2026-10" and data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["source_url"].endswith("oct-2026/640103.xlsx")
    assert data["meta"]["total"] == len(data["results"]) == 33
    eggs = next(r for r in data["results"] if r["category"] == "Eggs")
    assert eggs["monthly_percent"] == 0.7 and eggs["annual_percent"] == -0.4
    return raw


def main():
    check_fixture()
    print("[PASS] fixture: October 2026 ABS categories, signs and provenance")
    data = cli.lookup(["--match", "milk"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert data["meta"]["total"] == 33
    assert any(r["category"] == "Milk" and r["annual_series"] for r in data["results"])
    print("[PASS] live: ABS milk series", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
