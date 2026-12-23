#!/usr/bin/env python3
"""Check trimmed card markup, then fetch the current exhibition list."""
from pathlib import Path
from unittest.mock import patch

import cli


def fixture():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    events = (root / "events.html").read_text(encoding="utf-8")
    exhibitions = (root / "exhibitions.html").read_text(encoding="utf-8")
    with patch.object(cli, "PAGE_SIZE", 1):
        total, rows = cli.parse_page(events, "events", 1)
        assert total == 2 and rows[0]["categories"] == ["Tours", "Workshops"]
        assert rows[0]["title"] == "Test hīkoi & tour"
    total, rows = cli.parse_page(exhibitions, "exhibitions", 1)
    assert total == 1 and rows[0]["end"] == "2027-02-01"
    return events, exhibitions


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture dates, labels and categories")
    data = cli.lookup(["exhibitions"])
    if "error" in data:
        error = data["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert len(data["results"]) == data["meta"]["listed"] > 0
        assert all(row["admission"] for row in data["results"])
        print("[PASS] live gallery exhibitions", data["meta"]["listed"])
