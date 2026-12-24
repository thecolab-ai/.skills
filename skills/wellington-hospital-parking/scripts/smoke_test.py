#!/usr/bin/env python3
"""Verify visitor parking."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
KENEPURU = (FIXTURES / "kenepuru.html").read_text()
WELLINGTON = (FIXTURES / "wellington.html").read_text()


def check_fixture():
    data = cli.parse(SAMPLE, "hutt")
    assert data["meta"]["latest_data"] is None and data["meta"]["total"] == 2
    assert "48 continuous hours" in data["results"][1]["paragraphs"][-1]
    assert "$10 for 5" in data["results"][1]["paragraphs"][0]
    assert cli.parse(KENEPURU, "kenepuru")["results"][0]["paragraphs"][-1] == "Parking is free."
    rows = cli.parse(WELLINGTON, "wellington")["results"]
    assert rows[1]["heading"] == "Mobility parking" and len(rows[1]["paragraphs"]) == 5
    assert "$6 on weekends" in rows[2]["paragraphs"][0]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] Parking fixtures")
    run = subprocess.run([sys.executable, cli.__file__, "wellington", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 4
        print("[PASS] Parking", data["meta"]["hospital"])
