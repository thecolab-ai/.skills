#!/usr/bin/env python3
"""Check the trimmed source sheet and one bounded live query."""
import io
import zipfile
from datetime import date
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "listing.html").read_text(encoding="utf-8")
XML = (FIXTURES / "licences.xml").read_bytes()
TODAY = date(2026, 12, 23)


def book(xml=XML):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(cli.SHEET, xml)
    return buf.getvalue()


def check_fixture():
    stamp, url = cli.latest(PAGE, TODAY)
    assert stamp == date(2026, 11, 30) and url.endswith("30_November_2026.xlsx")
    records = list(cli.rows(book(), stamp))
    assert len(records) == 3 and records[1]["trading_hours"] == "Trading to 1am"
    assert records[2]["patron_capacity"] is None
    assert {r["category"] for r in records if r["postcode"] == "3350"} == {"Full Club Licence", "Limited Licence"}


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture listing, licences and absent capacity")
    result = cli.read(["--postcode", "3000", "--limit", "1"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error)
        else:
            print("[FAIL]", error)
            raise SystemExit(1)
    else:
        assert result["results"][0]["postcode"] == "3000" and result["meta"]["paging_complete"]
        print("[PASS] live snapshot", result["meta"]["latest_data"], result["meta"]["total"], "licences")
