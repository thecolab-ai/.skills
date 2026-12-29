#!/usr/bin/env python3
"""Check sample records and a live postcode with a leading zero."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2026-12-23T00:00:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    stamp, counts = cli.directory(data["page"], NOW.date())
    rows, removed, skipped = cli.parse(data["csv"], counts, None, "example", "QLD")
    assert stamp.isoformat() == "2026-07-01" and removed == 1 and not skipped
    assert [r["postcode"] for r in rows] == ["0300", "2346"]
    assert rows[-1]["postcode_type"] is None and rows[-1]["record_note"] is None
    return data


def main():
    fixture()
    print("[PASS] fixture removed record and missing fields")
    proc = subprocess.run([sys.executable, cli.__file__, "--locality", "Darwin", "--state", "NT", "--json"],
                          timeout=55, text=True, capture_output=True)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if proc.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert all(r["state"] == "NT" and r["locality"].upper() == "DARWIN" for r in data["results"])
    assert "0800" in {r["postcode"] for r in data["results"]}
    print("[PASS] live Darwin NT", data["meta"]["directory_rows"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
