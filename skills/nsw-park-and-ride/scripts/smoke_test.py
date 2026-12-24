#!/usr/bin/env python3
"""Check NSW Park&Ride result shape, times and readings."""
from datetime import datetime
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T14:30:00+00:00")


def fixture():
    doc = cli.parse(SAMPLE, None, {}, NOW)
    a, b, c = doc["results"]
    assert doc["meta"]["partial"] and doc["meta"]["unknown_count"] == 1
    assert a["age_seconds"] == 450 and a["available"] == 9
    assert b["available"] == 0 and b["reported_at"].endswith("+11:00")
    assert c["available"] is None and c["occupied"] is None and c["unknown_reason"]


def main():
    fixture()
    print("[PASS] fixture: recent, full and stale car parks")
    doc = cli.run([])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert len(doc["results"]) == m["returned"] == m["total"] - m["skipped_count"] > 0
    assert any(r["reported_at"] for r in doc["results"])
    assert all(r["available"] is None or
               (0 <= r["age_seconds"] <= 900 and r["occupied"] + r["available"] == r["capacity"])
               for r in doc["results"])
    print("[PASS] live:", m["returned"], "locations,", m["unknown_count"], "unknown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
