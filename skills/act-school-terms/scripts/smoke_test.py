#!/usr/bin/env python3
"""Check an excerpt of the 2027 row and the five-year ACT calendar."""
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T12:00:00+00:00")


def fixture(sample=SAMPLE):
    cells = ""
    for row in (sample["headers"], sample["year"]):
        cells += "<tr>" + "".join(f"<tc><p><t>{value}</t></p></tc>" for value in row) + "</tr>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("word/document.xml", f"<document><body><p><t>{sample['heading']}</t></p>"
                         f"<tbl>{cells}</tbl></body></document>")
        archive.writestr("docProps/core.xml", f"<props><modified>{sample['modified']}</modified></props>")
    return buf.getvalue()


def check_fixture():
    with patch.object(cli, "YEARS", ("2027",)):
        stamp, rows = cli.parse(fixture(), NOW)
    assert stamp == "2025-03-19T20:51:00Z" and len(rows) == 4
    assert rows[0]["new_students_start"] == "2027-02-01" and rows[0]["continuing_students_start"] == "2027-02-02"
    assert rows[-1]["term_end"] == "2027-12-17"
    print("[PASS] fixture four terms and different first days")


def main():
    check_fixture()
    result = cli.lookup(["2026"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert result["meta"]["calendar_terms"] == 20 and len(result["results"]) == 4
    assert result["results"][0]["new_students_start"] == "2026-01-30"
    assert result["results"][0]["continuing_students_start"] == "2026-02-02"
    print("[PASS] live 20 terms and 2026 start dates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
