#!/usr/bin/env python3
"""Check an example notice and the live Current tab."""
from pathlib import Path
import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/current.html").read_text()


def fixture():
    total, rows = cli.page_rows(PAGE, 1)
    item, = rows
    assert total == 1 and item["number"] == "REF-001" and item["kind"] == "Quote"
    assert item["closing_at"] == "2023-06-05T14:00:00+09:30" and item["title"] == "Depot's pipes & fittings"
    print("[PASS] fixture notice and ACST deadline")


if __name__ == "__main__":
    fixture()
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(int(not skip))
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == len(data["results"])
    assert all(r["closing_at"].endswith("+09:30") for r in data["results"])
    print("[PASS] live NT current notices", meta["total"], "on", len(meta["pages"]), "pages")
