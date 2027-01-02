#!/usr/bin/env python3
"""Fixture checks, then one live read of each IRD list."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import check_fixture


def live(*args):
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), *args, "--json"],
                          capture_output=True, text=True, timeout=100)
    data = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] {args[0]}: {data['error']['message']}")
        return None
    assert done.returncode == 0, data.get("error")
    return data


def main():
    check_fixture()
    print("[PASS] fixture providers, certifiers and failures")
    providers = live("providers", "--limit", "500")
    if providers:
        rows, meta = providers["results"], providers["meta"]
        assert len(rows) >= 100 and sum(bool(row["research_area"]) for row in rows) > 0.9 * len(rows)
        assert meta["latest_data"] >= "2026-11-13" and "@" not in json.dumps(rows)
        print(f"[PASS] live: {len(rows)} providers, page updated {meta['latest_data']}")
    certifiers = live("certifiers")
    if certifiers:
        rows, meta = certifiers["results"], certifiers["meta"]
        assert any(row["certifier_status"] == "Approved" for row in rows) and meta["latest_data"] >= "2025-01-06"
        print(f"[PASS] live: {len(rows)} certifiers, page updated {meta['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
