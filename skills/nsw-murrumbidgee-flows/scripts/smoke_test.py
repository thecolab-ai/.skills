#!/usr/bin/env python3
"""Check WaterInsights excerpts and the live reach roster."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["sample"]
IDS = {"400000151", "400000152", "400000610"}


def check_fixture():
    with patch.object(cli, "REACHES", IDS):
        rows = cli.parse(SAMPLE, date(2026, 12, 24))
    assert len(rows) == 3 and rows[0]["reach_name"] == "Gundagai To Wagga"
    assert rows[0]["flow_rate"] == 10152.7 and rows[1]["flow_rate"] == 8525.3
    assert rows[-1]["unit"] == "ML/d" and not rows[-1]["stale"]


if __name__ == "__main__":
    check_fixture()
    live = cli.request([])
    if "error" in live and live["error"]["code"] in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert "error" not in live, live.get("error")
        m = live["meta"]
        assert m["returned"] == m["total"] == 27 and m["paging_complete"]
        assert all(r["unit"] == "ML/d" and r["date"] <= m["latest_data"] for r in live["results"])
        print("[PASS] fixture and live", m["latest_data"], m["total"], "reach rates")
