#!/usr/bin/env python3
"""Check trimmed NSW quarterly lists and the newest public index."""
from pathlib import Path

import cli


def sample(key):
    return (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / f"{key}.html").read_text(encoding="utf-8")


def check_fixture():
    years = cli.years(sample("years"))
    assert years[2023].endswith("/2023") and years[2026].endswith("2026-ministers-diary-disclosures")
    rows = cli.parse(sample(2026), 2026)
    assert len(rows) == 6 and rows[0]["quarter"] == 3 and rows[0]["label"] == "NSW Premier (PDF 220.67KB)"
    older = cli.parse(sample(2023), 2023)
    assert len(older) == 7 and len({r["url"] for r in older}) == 6


def main():
    check_fixture()
    print("[PASS] fixture: year paths, quarter headings and repeated links")
    data = cli.run(["find"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"] and data["meta"]["matched"] == data["meta"]["total"]
    print("[PASS] live:", data["meta"]["total"], "listings through", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
