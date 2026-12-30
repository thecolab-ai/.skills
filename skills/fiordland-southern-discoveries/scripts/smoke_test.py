#!/usr/bin/env python3
"""Verify the comparison array offline and live."""
from pathlib import Path
import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/compare.html").read_text(encoding="utf-8")


def fixtures():
    rows, meta = cli.parse(PAGE)
    assert len(rows) == 4 and not meta["partial"]
    assert rows[0]["from_nzd"] == "179.00" and rows[0]["journey_departs"] is None
    assert rows[0]["main_duration"] == "1h 45 mins"
    assert rows[0]["total_duration_label"] == rows[0]["outbound_duration"]
    assert rows[1]["departure_warning"] and rows[1]["journey_departs"] == ["Queenstown"]
    assert rows[2]["product_url"] == rows[3]["product_url"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["total"] and not data["meta"]["partial"]
    print("[PASS] live experiences", data["meta"]["total"])
