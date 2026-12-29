#!/usr/bin/env python3
"""Check the notice fixture and the live harbour index."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    data = cli.parse(SAMPLE, "", datetime(2026, 12, 23, tzinfo=cli.nztime.NZ))
    item, pdf = data["results"]
    assert item["posted"] == "2026-12-22T15:17:00+13:00" and item["url"].endswith("example1")
    assert pdf["posted"] is None and pdf["title"] == "Example & Direction"
    assert data["meta"]["latest_data"] == item["posted"] and data["meta"]["paging_complete"]
    assert data["meta"]["total"] == 2


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture timestamps, summaries and documents")
    run = subprocess.run([sys.executable, cli.__file__, "--json"],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        meta = data["meta"]
        assert meta["listings"] + meta["documents"] == len(data["results"]) == meta["total"]
        print("[PASS] live", meta["listings"], "listings", meta["documents"], "documents")
