#!/usr/bin/env python3
"""Check an ATO extract and the current alcohol duty schedule."""
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/rates.html").read_text(encoding="utf-8")
    rows, meta = cli.parse_page(page, date(2026, 8, 3), date(2026, 12, 23))
    assert meta["latest_data"] == "2026-12-08" and len(rows) == 19
    assert rows[0]["rate"] == "55.83" and rows[-1]["tariff"] == "3.10"
    assert rows[-1]["rate"] == "110.15" and rows[-2]["rate"] == "Free"
    assert all(r["rate"] == "43.39" for r in rows[7:9])
    return page


def main():
    check_fixtures()
    print("[PASS] fixture beer containers, spirit rates and free entries")
    result = cli.lookup([cli.datetime.now(ZoneInfo("Australia/Sydney")).date().isoformat()])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert {r["tariff"] for r in result["results"]} == set(cli.ITEMS)
    assert result["meta"]["total"] == 19 and result["meta"]["complete"]
    print("[PASS] live ATO alcohol rates", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
