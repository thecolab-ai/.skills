#!/usr/bin/env python3
"""Offline fixture check plus a bounded live probe of the select-committee feed."""
import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from select_committees import normalise, normalise_call  # noqa: E402

fixture = json.loads((SKILL / "tests/fixtures/feed.json").read_text(encoding="utf-8"))
call = normalise(fixture["open"], "2026-12-22T00:00:00Z", "submissions")
detail = normalise_call(fixture["open_detail"], "2026-12-22T00:00:00Z")
assert call["closing_date"] is None and detail["closing_date"] is None and "no closing date has been set" in detail["description"]
assert "2099" not in json.dumps([call, detail])
print("[PASS] fixture open call with no closing date set")

for argv, check in (
    (["committees"], lambda p: len(p["data"]) >= 10 and all(row["parliament"] >= 55 for row in p["data"])),
    (["open-submissions", "--limit", "5"], lambda p: isinstance(p["data"], list) and "2099" not in json.dumps(p)),
    (["reports", "--since", "2026-09-01", "--limit", "2"], lambda p: p["data"] and p["data"][0]["date"] >= "2026-09-01"),
):
    run = subprocess.run([sys.executable, str(SKILL / "scripts/cli.py"), *argv, "--json"], capture_output=True, text=True, timeout=120)
    if run.returncode == 0:
        assert check(json.loads(run.stdout)), run.stdout[:500]
        print(f"[PASS] live select committees {argv[0]}")
    elif run.returncode in {4, 5}:
        print(f"[SKIP] Parliament blocked/unavailable: {run.stderr.strip()[:200]}")
    else:
        print(run.stderr, file=sys.stderr)
        raise SystemExit(1)
