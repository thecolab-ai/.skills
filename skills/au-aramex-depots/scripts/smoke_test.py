#!/usr/bin/env python3
"""Check directory links, a detail fixture and one live depot."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    with patch.object(cli, "fetch_text", side_effect=[data["index"], data["detail"]]):
        row = cli.run(["Riverina"])["results"][0]
    assert row["address"] == "45 Example St, Sample, NSW 2000"
    assert row["trading_hours"][1] == {"days": "Sat", "hours": "Closed"}
    return data


def main():
    fixture()
    print("[PASS] fixture address and Saturday closure")
    run = subprocess.run([sys.executable, cli.__file__, "Sydney", "--json"],
                         timeout=40, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["results"][0]["state"] == "NSW" and data["results"][0]["trading_hours"]
    print("[PASS] live Sydney detail and directory", data["meta"]["directory_count"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
