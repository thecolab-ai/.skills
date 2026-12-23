#!/usr/bin/env python3
"""Check trimmed QLDC records and the full meter inventory."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/meters.json").read_text())


def fixtures():
    edit = cli.instant(SAMPLE["layer"]["editingInfo"]["dataLastEditDate"])
    rows = [cli.meter(f, edit) for f in SAMPLE["data"]["features"]]
    assert rows[1]["tariff"] == 4 and rows[1]["max_stay_minutes"] == 600
    assert rows[2]["asset_status"] == "Removed"
    assert rows[3]["max_stay_hours"] == 13.3 and "unknown" in rows[3]["warning"]


def main():
    fixtures()
    print("[PASS] fixture hourly tariff, ambiguous hours, removed meter")
    data = cli.read([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    m = data["meta"]
    assert m["returned"] + m["removed"] == m["total"] and m["paging_complete"]
    print("[PASS] live complete council parking meter register")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
