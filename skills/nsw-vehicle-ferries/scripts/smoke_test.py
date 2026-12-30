#!/usr/bin/env python3
"""Check NSW ferry cards and a live river search."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
SECTIONS = {k: cli.SECTIONS[k] for k in SAMPLE["cards"]}
NOW = datetime.fromisoformat("2026-12-23T12:00:00+11:00")
PAGE = (f'<html><meta property="article:modified_time" content="{SAMPLE["modified"]}" />'
        "<h2>Ferry operating times and details</h2>" + "".join(SAMPLE["cards"].values()) + "</html>")


def check_fixture():
    with patch.object(cli, "SECTIONS", SECTIONS):
        stamp, rows = cli.parse(PAGE, NOW.date())
    assert stamp == "2026-12-03" and len(rows) == 3
    assert rows[0]["operating_times"][3] == "Mortlake side"
    assert "low tide" in rows[1]["capacity_notes"][1]
    assert rows[2]["trip_minutes"] == 6 and "caravans" in rows[2]["capacity_notes"][0]
    print("[PASS] fixture bank times, vehicle restrictions and duration")


def main():
    check_fixture()
    data = cli.lookup(["--match", "Murray River"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["listed"] == 9
    assert {r["name"] for r in data["results"]} == {"Speewa ferry", "Wymah ferry"}
    print("[PASS] live 2 Murray crossings among 9 listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
