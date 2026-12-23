#!/usr/bin/env python3
"""Test workbook discovery, saved flags, list boundaries and failures."""
import io
import json
import zipfile
from copy import deepcopy
from xml.etree import ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
ARGS = ["ceiling", "--search", "r3.6"]
URL = cli.SITE + "/assets/EECA-Resources/Product-regulations/List-of-accepted-insulation-products-14-December-2026.xlsx"


def workbook(rows=FIX["rows"], title=FIX["title"]):
    out = io.BytesIO()
    strings = ET.Element("sst")
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Instructions"/><sheet name="Ceiling"/>'
                         '<sheet name="Underfloor"/><sheet name="Wall"/></sheets></workbook>')
        for i, records in enumerate(({"1": [title]}, rows), 1):
            sheet = ET.Element("worksheet")
            data = ET.SubElement(sheet, "sheetData")
            for number, values in records.items():
                row = ET.SubElement(data, "row", r=number)
                for col, value in zip("ABCDEFGHI", values):
                    cell = ET.SubElement(row, "c", r=col + number)
                    if number in ("4", "5") and col in "GH":
                        cell.set("t", "str")
                        ET.SubElement(cell, "f").text = "unused"
                    elif isinstance(value, str):
                        cell.set("t", "s")
                        ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                        value = len(strings) - 1
                    ET.SubElement(cell, "v").text = str(value)
            archive.writestr(f"xl/worksheets/sheet{i}.xml", ET.tostring(sheet))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return out.getvalue()


def check(body, code=0, args=ARGS, source=FIX["index"]):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", URL)), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == cli.OWNER
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    return data


def check_fixtures():
    body = workbook()
    data = check(body)
    meta = data["meta"]
    assert meta["source_url"] == URL and meta["index_url"] == cli.PAGE
    assert meta["latest_data"] == "2026-11" and meta["filename_date"] == "2026-12-14"
    assert meta["worksheet_rows"] == 2 and meta["total"] == meta["returned"] == 1
    row, = data["results"]
    assert row["brand"] == "GreenStuf" and row["r_value"] == 3.6
    assert list(row["zone_flags"].values()) == ["Yes", "Lower Spec"]
    assert check(body, args=["ceiling"])["meta"]["total"] == 2
    for key, col, value in (("4", 6, "TBD"), ("5", 4, "NaN"), ("3", 5, "Other"),
                            ("7", 1, ""), ("1", 0, "Other sheet")):
        rows = deepcopy(FIX["rows"])
        rows[key][col] = value
        check(workbook(rows), 6)
    for key in ("4", "6", "7"):
        check(workbook({k: v for k, v in FIX["rows"].items() if k != key}), 6)
    check(body[:-50], 6)
    check(body, 6, source="")
    check(body, 6, source=FIX["index"].replace("2026", "2999"))
    check(workbook(title=FIX["title"].replace("2026", "2999")), 6)
    check(body, 2, ["other"])
    check(body, 2, ["ceiling", "--search", "absent"])
    check(body, 2, ["ceiling", "--page", "2"])
    check(body, 4, source=cli.nzfetch.Blocked("blocked"))
    check(body, 5, source=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check(body, 4, source=limited)["retry_after"] == "60"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("workbook discovery, dates, flags, completeness and errors")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
