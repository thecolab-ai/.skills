#!/usr/bin/env python3
"""Check an exchange-only retailer and the live directory."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/directory.html").read_text()
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture():
    with patch.object(cli, "MIN_RETAILERS", 2), patch.object(cli, "MIN_CARDS", 2):
        rows, choices, stamp = cli.directory(PAGE, NOW)
    assert choices == ["Kids", "Shopping"] and stamp.startswith("2026-07-23")
    assert rows[0]["methods"] == ["exchange"] and rows[0]["cards"] == ["Kids"]
    assert rows[1]["restriction"] == "Some locations excluded."


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture card labels, restrictions and shopping methods")
    data = cli.lookup(["--card", "Kids"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    assert data["results"] and all("Kids" in row["cards"] for row in data["results"])
    print("[PASS] live Kids listings", len(data["results"]), "of", data["meta"]["total"])
