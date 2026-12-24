#!/usr/bin/env python3
"""Check notices across DST boundaries and fetch the live listing."""
from datetime import datetime
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-07-01T10:00:00+00:00")


def fixture():
    doc = cli.parse(SAMPLE, None, None, {}, NOW)
    a, b = doc["results"]
    assert doc["meta"]["latest_data"] == "2026-06-01T14:00:00+10:00"
    assert a["details"] == "Test notice.\nFurther details & conditions."
    assert b["details"] is None and not b["stops"] and b["lines"][0]["route"] == "X10"
    fall, spring = a["validity"]
    assert fall["start"] == "2026-04-05T02:30:00+11:00" and fall["end"] == "2026-04-05T02:30:00+10:00"
    assert fall["ended_at_retrieval"] and not spring["ended_at_retrieval"]
    assert spring["start"] == "2026-10-04T01:30:00+10:00" and spring["end"] == "2026-10-04T03:30:00+11:00"
    assert b["validity"][0]["end"] is None and b["validity"][0]["source_end"].startswith("2500-")


def main():
    fixture()
    print("[PASS] fixture: repeated hours, HTML and unknown end")
    doc = cli.run([])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (2, 4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert len(doc["results"]) == m["returned"] == m["total"] - m["skipped_count"] - m["infrastructure_count"] > 0
    assert all((r["stops"] or r["lines"]) and r["validity"] and r["title"] and r["url"] for r in doc["results"])
    print("[PASS] live:", m["returned"], "notices of", m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
