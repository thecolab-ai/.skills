#!/usr/bin/env python3
"""Check reporting dates, NS markers and the live season resource."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
TOTAL = {"count": "3", "count_micro_result": "2", "max_updated_at": SAMPLE[0][":updated_at"]}
NOW = datetime.fromisoformat("2026-12-24T11:00:00+11:00")


def check_fixture():
    with patch.object(cli, "SITES", 2):
        records = cli.parse(TOTAL, SAMPLE, NOW)
    group, = records.values()
    assert [r["micro_result"] for r in group] == ["NS", "270"]
    assert group[0]["micro_compliance"] == "No" and group[0]["date"] == "2026-12-22"
    print("[PASS] fixture preserves NS and skips empty future rows")


def main():
    check_fixture()
    data = cli.lookup(["--date", "2026-10-19"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"]["message"])
        return 1
    if not data["results"]:
        assert data["meta"]["published_rows"] == 0 and data["meta"]["paging_complete"]
        print("[PASS] No published samples")
        return 0
    assert len(data["results"]) == 17 and data["meta"]["paging_complete"]
    assert any(r["site"] == "LT/7" and r["micro_result"] == "<2" for r in data["results"])
    print("[PASS] 17 sites including a qualified reading")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
