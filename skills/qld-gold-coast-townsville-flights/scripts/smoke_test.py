#!/usr/bin/env python3
"""Check an offline board and one live snapshot per airport."""
from datetime import datetime
from pathlib import Path

import cli

SAMPLE = (Path(__file__).parents[1] / "tests/fixtures/flights.xml").read_bytes()
NOW = datetime.fromisoformat("2026-07-07T14:00:00+00:00")


def fixture():
    rows, skipped, updated = cli.parse(SAMPLE, "OOL", NOW)
    assert not skipped and updated.isoformat() == "2026-07-07T23:56:00+10:00"
    a, d = rows
    assert a["codeshares"] == ["AB123", "CD23"] and a["estimated"] == "2026-07-08T00:19:00+10:00"
    assert a["reclaim"] == "1" and a["gate"] is None
    assert d["public_message"] == "Cancelled" and d["estimated"] is None and d["gate"] == "International"
    assert "actual" not in d and "Internal" not in str(rows)


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture overnight, codeshares, visibility and public messages")
    for code in cli.AIRPORTS:
        doc = cli.lookup(["--airport", code])
        if doc.get("error", {}).get("code") in (4, 5):
            print("[SKIP] live", code, doc["error"]["message"])
            continue
        assert doc["results"], doc.get("error")
        assert all(r["scheduled"].endswith("+10:00") and r["flight"] for r in doc["results"])
        print("[PASS] live", code, doc["meta"]["latest_data"], doc["meta"]["returned"],
              "listings, skipped", doc["meta"]["skipped_count"])
