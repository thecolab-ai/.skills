#!/usr/bin/env python3
"""Check a sample and probe the eBus fare page once."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    data = cli.parse(SAMPLE, 2)
    assert data["meta"]["effective_date"] is None and data["meta"]["currency"] == "NZD"
    assert [r["fare"] for r in data["results"]] == [
        "$1.02", "Free", "Free", "$2.02", "$2.02", "$2.02", "$2.02", "$3.02", "$0.00", "$4.02", "$5.02"]
    assert "Omitted sample price" not in str(data)
    assert data["meta"]["areas"][1]["routes"] == "Route B"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture fare columns, merged cells and zone descriptions")
    run = subprocess.run([sys.executable, cli.__file__, "--zones", "2", "--json"],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"]) == 11
        print("[PASS] live 2 zones", [r["fare"] for r in data["results"]])
