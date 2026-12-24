#!/usr/bin/env python3
"""Check a trimmed price grid and live Waikawa table."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()



def check_fixture():
    data = cli.parse(SAMPLE, "picton")
    rows = data["results"]
    assert rows[0]["prices_nzd"] == {"annual_per_metre": 212.50}
    assert rows[1]["prices_nzd"] == {"annual": 7000, "monthly": 595}
    assert rows[1]["table_notes"] == ["(Catamaran Berths - POA)"]
    assert rows[-1]["prices_nzd"]["daily"] == "POA"
    assert data["meta"]["effective_date"] is None and data["meta"]["paging_complete"]
    assert data["meta"]["total"] == 7


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture prices, units and notes")
    run = subprocess.run([sys.executable, cli.__file__, "waikawa", "--json"],
                         capture_output=True, text=True, timeout=30)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        meta = data["meta"]
        assert meta["tables"] == 6 and meta["total"] == len(data["results"])
        assert "daily" in data["results"][-1]["prices_nzd"]
        print("[PASS] live Waikawa entries", meta["total"])
