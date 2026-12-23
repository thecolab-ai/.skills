#!/usr/bin/env python3
"""Check an excerpt and a live DATA SA release."""
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
TODAY = date(2026, 12, 23)


def catalogue():
    return json.loads((DIR / "catalogue.json").read_text())


def workbook(old=None, new=None):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for path in DIR.glob("*.xml"):
            data = path.read_text()
            if old:
                data = data.replace(old, new)
            prefix = "xl/" if path.stem == "sharedStrings" else "xl/worksheets/"
            archive.writestr(prefix + path.name, data)
    return out.getvalue()


def fixtures():
    package = catalogue()
    package["result"]["resources"].reverse()
    year, q, _ = cli.latest(package, TODAY)
    assert (year, q) == (2026, 3)
    sample = workbook()
    rows = cli.parse(sample, year, q, "west beach")
    assert [r["city"] for r in rows] == ["CHARLES STURT", "WEST TORRENS"]
    assert rows[0]["current"] == dict(quarter="2026-Q3", sales=11, median_aud=1712500)
    assert rows[1]["prior_year"] == dict(quarter="2025-Q3", sales=8, median_aud=1445500)
    blank, = cli.parse(sample, year, q, "ashton")
    assert blank["current"]["sales"] is None and blank["current"]["median_aud"] is None


def main():
    fixtures()
    print("[PASS] fixture quarter selection, repeated suburb and blank cells")
    data = cli.lookup(["Norwood", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert all(r["suburb"].casefold() == "norwood" for r in data["results"])
    print("[PASS] live suburb lookup", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
