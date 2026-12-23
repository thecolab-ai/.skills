#!/usr/bin/env python3
"""Check the trimmed RTA workbook and one live postcode."""
import io
import zipfile
from datetime import date
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
TODAY = date(2026, 12, 23)


def workbook(change=None):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for path in FIXTURES.glob("*.xml"):
            content = path.read_text(encoding="utf-8")
            if change and change[0] == path.stem:
                assert change[1] in content
                content = content.replace(change[1], change[2], 1)
            prefix = "xl/" if path.stem == "sharedStrings" else "xl/worksheets/"
            archive.writestr(prefix + path.name, content)
    return output.getvalue()


def fixtures():
    data = cli.parse(workbook(), "4000", TODAY)
    assert data["meta"]["latest_data"] == "Sep Qtr 2026" and data["meta"]["updated"] == "2026-10-01"
    assert data["meta"]["missing_medians"] == 4 and len(data["results"]) == 8
    assert data["results"][1] == dict(postcode="4000", dwelling="Flat 2",
                                     median_aud_per_week=830, new_bonds_lodged=313)
    assert data["results"][3]["median_aud_per_week"] is None
    assert data["results"][3]["new_bonds_lodged"] == 4


def main():
    fixtures()
    print("[PASS] fixture weekly rents, unpublished cells and bonds")
    data = cli.lookup(["4000", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) == 8
    assert any(r["median_aud_per_week"] and r["new_bonds_lodged"] for r in data["results"])
    print("[PASS] live postcode 4000", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
