#!/usr/bin/env python3
"""Check notice structure and the live council listing."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/notices.html").read_text(encoding="utf-8")
DAY = date(2024, 12, 24)


def check_fixture():
    rows, stamp = cli.parse(SAMPLE, DAY)
    assert len(rows) == 3 and stamp.isoformat() == "2023-12-10"
    assert rows[0]["label_timing"] == "past label" and rows[0]["notice_lines"][2] == "Example Valley"
    assert rows[1]["label_timing"] == "label includes today"
    assert rows[1]["linked_assets"][-1] == "https://www.ecan.govt.nz/assets/example.jpg"
    assert rows[2]["date_label"] is None and rows[2]["notice_lines"][-2:] == ["Stage 2", "South"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: dates, list items, links and nested headings")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) > 0
        assert data["meta"]["paging_complete"] and all(r["notice_lines"] for r in data["results"])
        print("[PASS] live", data["meta"]["total"], "notices, footer", data["meta"]["page_footer_date"])
