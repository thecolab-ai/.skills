#!/usr/bin/env python3
"""Check the published layout and live calendar."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()


def fixture():
    doc = cli.parse(SAMPLE, "86", {}, "2026-12-01")
    a, b = doc["results"]
    assert doc["meta"]["latest_data"] == "2027-01-01" and not doc["meta"]["all_dates_past"]
    assert a["routes"] == ["All Trams"] and a["detail_url"] == cli.BASE + "/service-changes/example"
    assert a["time"] is None and a["information"] == "Example holiday timetable"
    assert b["start_date"] == b["end_date"] == "2026-12-01"
    assert b["area"] == "Example & Main" and b["detail_url"] is None


def main():
    fixture()
    print("[PASS] fixture: all routes, year boundary and optional fields")
    doc = cli.run([])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert len(doc["results"]) == m["returned"] == m["total"] - m["skipped_count"]
    assert not m["all_dates_past"] and all(r["routes"] and r["information"] for r in doc["results"])
    print("[PASS] live: calendar notices", m["returned"], "through", m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
