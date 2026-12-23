#!/usr/bin/env python3
"""Exercise the sample and probe the council register."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime(2026, 12, 23, 10, 40, tzinfo=timezone.utc)


def check_fixture():
    a, b = [cli.parse(f, NOW)["properties"] for f in SAMPLE["features"]]
    assert a["date"] == "2026-06-02" and a["date_relative_to_nz_today"] == "past"
    assert a["notes"] is None and b["notes"] == "Sample update"
    assert b["date_relative_to_nz_today"] == "future"
    assert b["feed_updated_utc"] == "2026-12-23T10:35:13.7307339Z"
    assert cli.parse(SAMPLE["features"][1], NOW.replace(hour=11))["properties"]["date_relative_to_nz_today"] == "today"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture RAMM dates, NZ midnight, future event and notes")
    run = subprocess.run([sys.executable, cli.__file__, "--json"], capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["returned"] == len(data["results"]) > 0
        print(f"[PASS] live {len(data['results'])} mapped notices")
