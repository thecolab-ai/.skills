#!/usr/bin/env python3
"""Check both layers offline, then a broad live extent."""
import json
from pathlib import Path
import time
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/works.json").read_text())
ROAD = ["--road", "test"]


def replies():
    for name, sample in zip(("Roadworks_Points", "Roadworks_Lines"), SAMPLES):
        yield {"name": name, "editingInfo": {"dataLastEditDate": int(time.time() * 1000)}}
        yield {"objectIds": [1]}
        yield sample


def fixtures():
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies()):
        data = cli.read(ROAD)
    assert data["meta"]["total"] == data["meta"]["returned"] == 2
    point, line = data["results"]
    assert point["start"] == "2026-07-02T00:00:00+12:00"
    assert point["end"] == "2026-12-01T13:00:00+13:00" and line["end"] != point["end"]
    assert point["section"] == "RP 1" and line["section"] is None
    assert point["layer"] == 0 and line["layer"] == 1


def main():
    fixtures()
    print("[PASS] fixture layers and daylight saving")
    data = cli.read(["--bbox", "175,-41,179,-38"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live works features", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
