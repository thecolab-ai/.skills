#!/usr/bin/env python3
"""Check displayed time and one complete monthly saleyard calendar."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


if __name__ == "__main__":
    row = cli.sale(SAMPLE["event"], "2027-01-04", "calendar")
    assert row["start"] == "9:00 am" and row["state"] == "NSW"
    print("[PASS] fixture start time")
    doc = cli.lookup(["2027-01"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    m = doc["meta"]
    assert m["verified_sales"] + m["skipped_count"] + m["excluded_other_events"] == m["total_events"]
    assert all(r["date"].startswith("2027-01-") for r in doc["results"])
    print("[PASS]", m["matched"], "sales. Skipped", m["skipped_count"])
