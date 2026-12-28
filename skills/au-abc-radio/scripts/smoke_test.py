#!/usr/bin/env python3
"""Check an overnight guide and the current station day."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def fixture():
    doc = cli.parse(SAMPLE, "LOCAL_SYDNEY", cli.ZoneInfo("Australia/Sydney"), cli.datetime(2026, 12, 24).date(), {})
    m = doc["meta"]
    assert m["returned"] == 3 and not m["partial"] and m["guide_end"] == "2026-12-25T02:00:00+11:00"
    assert doc["results"][0]["presenters"] is None
    assert doc["results"][1]["presenters"] == ["Example host"]


def main():
    fixture()
    print("[PASS] fixture: repeated programme and overnight end")
    doc = cli.lookup(["Sydney"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert m["returned"] == len(doc["results"]) and m["service"] == "LOCAL_SYDNEY"
    if not doc["results"]:
        assert m["total"] == 0 and "No programmes listed" in m["notice"]
    assert all(r["start"].startswith(m["latest_data"]) for r in doc["results"])
    print("[PASS] live guide", m["latest_data"], m["returned"], "partial", m["partial"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
