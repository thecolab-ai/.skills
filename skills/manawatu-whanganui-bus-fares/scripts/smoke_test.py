#!/usr/bin/env python3
"""Check a sample and probe the published fare page once."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    old, new, adult, cap = cli.parse(SAMPLE, 2)["results"]
    assert old["effective_from"] == "2025-04-03" and old["values"]["Adult Bee Card"] == "$11.02"
    assert new["effective_from"] == cap["effective_from"] == "2026-05-04"
    assert new["values"]["Adult Cash"] == "$25.02" and "cash" in new["supergold_note"]
    assert adult["effective_from"] is None and adult["values"]["Max Spend Each Week"] == "$33.02"
    assert cap["values"]["Adult"] == "$42.02" and cap["values"][cli.TRIPS] == "2"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture fare and cap dates, amounts and conditions")
    run = subprocess.run([sys.executable, cli.__file__, "--zones", "4", "--json"],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"]) == 4
        print("[PASS] live 4 zones", [(r["effective_from"], list(r["values"].values())[:2]) for r in data["results"]])
