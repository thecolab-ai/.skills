#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2026-12-23T12:06:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows, stamp, _, needs_refresh = cli.parse(data["domestic"], "rates", NOW)
    assert len(rows) == 8 and rows[0]["destinations"]["National"] == "from $2.22"
    assert stamp.startswith("2026-12-23") and needs_refresh is False
    return data


def main():
    fixture()
    print("[PASS] fixture Sydney rate labels and time")
    for mode in cli.HEADERS:
        p = subprocess.run([sys.executable, cli.__file__, mode, "--json"],
                           timeout=25, text=True, capture_output=True)
        data = json.loads(p.stdout)
        if p.returncode in (4, 5):
            print("[SKIP]", data["error"]["message"])
            return 0
        if p.returncode:
            print("[FAIL]", data["error"]["message"])
            return 1
        assert data["meta"]["total"] == len(data["results"]) > 0
        print("[PASS] live Sendle", mode, len(data["results"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
