#!/usr/bin/env python3
"""Check Sydney's repeated hour offline and one live station."""
from datetime import datetime
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-04-04T16:02:00+00:00")


def fixture():
    doc = cli.parse(SAMPLE, "triplej", NOW, {})
    later, earlier = doc["results"]
    assert doc["meta"]["latest_data"] == later["played_utc"] == "2026-04-04T16:01:00Z"
    assert later["played_sydney"] == "2026-04-05T02:01:00+10:00"
    assert earlier["played_sydney"] == "2026-04-05T02:59:00+11:00"
    assert later["title"] == "Sample B" and earlier["artist"] == "Example Band"


def main():
    fixture()
    print("[PASS] fixture UTC and repeated Sydney hour")
    doc = cli.lookup(["triplej"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (3, 4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert m["returned"] == len(doc["results"]) == m["page_count"] - m["skipped_count"]
    assert m["station"] == "triplej"
    if doc["results"]:
        assert m["latest_data"] == doc["results"][0]["played_utc"]
    else:
        assert m["total"] == 0 and "None listed" in m["note"]
    print("[PASS] live", m["returned"], "plays,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
