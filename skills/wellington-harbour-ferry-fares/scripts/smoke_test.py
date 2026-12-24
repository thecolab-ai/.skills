#!/usr/bin/env python3
"""Check both fare fixtures and a live island table."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()

ISLAND = (Path(__file__).resolve().parents[1] / "tests/fixtures/island.html").read_text()


def check_fixture():
    today = datetime(2026, 12, 24).date()
    bay = cli.parse(SAMPLE, "days-bay", today)
    assert bay["results"][1]["prices_nzd"] == {"1 way": None, "Return": None, "10 Trip": 70}
    assert bay["results"][-1]["prices_nzd"]["Return"] == 0
    assert bay["meta"]["valid_from"] == "2026-05-15" and bay["meta"]["total"] == 6
    island = cli.parse(ISLAND, "somes", today)
    assert island["meta"]["included_visitor_fee_nzd"] == 4 and island["meta"]["latest_data"] == "2026-05-10"
    assert island["results"][0]["prices_nzd"] == {"Return": 40}
    assert "Valid ID" in island["meta"]["conditions"] and island["meta"]["paging_complete"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixtures for both routes")
    run = subprocess.run([sys.executable, cli.__file__, "somes", "--json"],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        meta = data["meta"]
        assert len(data["results"]) == meta["total"] == 5
        print("[PASS] live island prices from", meta["valid_from"], "including NZD", meta["included_visitor_fee_nzd"])
