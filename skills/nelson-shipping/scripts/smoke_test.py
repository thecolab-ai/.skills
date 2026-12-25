#!/usr/bin/env python3
"""Check an offline port call and today's in-port list."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    row = cli.vessel(SAMPLE["vessels"][0], "in-port", datetime(2026, 12, 24))
    assert row["arrival"] == "2026-12-23T08:30" and not row["arrival_estimated"]
    assert row["departure"] == "2026-12-24T12:05" and row["departure_estimated"]
    assert not row["overdue_estimate"] and row["imo_as_listed"] is None


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture timestamps and labels")
    run = subprocess.run([sys.executable, cli.__file__, "in-port", "--json"],
                         capture_output=True, text=True, timeout=90)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        meta = data["meta"]
        assert meta["paging_complete"] and meta["total"] == len(data["results"]) > 0
        print("[PASS] live in-port calls", meta["total"])
