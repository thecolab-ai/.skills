#!/usr/bin/env python3
"""Check one venue fixture and one live schedule."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


TODAY = datetime(2026, 12, 24, tzinfo=cli.nztime.NZ).date()


def check_fixture():
    data = cli.parse(SAMPLE, cli.BASE, "cuba", TODAY, "test", TODAY)
    assert data["results"] == [dict(film="Example & Test", screen="Cinema 2", start="2026-12-24T12:00:00+13:00")]
    assert data["meta"]["latest_data"] == "2026-12-24" and data["meta"]["paging_complete"]
    assert data["meta"]["total"] == 1


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture session and date")
    run = subprocess.run([sys.executable, cli.__file__, "petone", "--json"],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5) or (run.returncode == 2 and "No matching sessions" in data["error"]["message"]):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        meta = data["meta"]
        assert len(data["results"]) == meta["total"] > 0 and meta["venue"] == "petone"
        print("[PASS] live Petone sessions", meta["total"])
