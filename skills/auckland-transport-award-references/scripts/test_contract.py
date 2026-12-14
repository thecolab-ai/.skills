#!/usr/bin/env python3
"""Check repository contracts plus the local CSV CLI and error envelopes."""
import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402


def invoke(register="register.csv", expected=0, extra=()):
    sample = SKILL / "tests" / "fixtures"
    completed = subprocess.run([
        sys.executable, str(SKILL / "scripts" / "cli.py"),
        "--register", str(sample / register), "--awards", str(sample / "awards.csv"),
        "--notices", str(sample / "notices.csv"), "--json", *extra,
    ], capture_output=True, text=True, timeout=10)
    assert completed.returncode == expected, completed.stdout
    assert not completed.stderr, completed.stderr
    payload = json.loads(completed.stdout)
    meta = payload["meta"]
    assert meta["source_url"] and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    if expected:
        assert payload["results"] == [] and payload["error"]["code"] == expected
    else:
        assert meta["latest_data"] == "2025-04-01"
        assert payload["results"][0]["counts"]["stem_only_entries"] == 1
        assert "Example One" not in completed.stdout


if __name__ == "__main__":
    report = audit_skill(SKILL)
    if report["ok"]:
        invoke()
        invoke(register="notices.csv", expected=6)
        invoke(expected=2, extra=("--end", "not-a-date"))
        report["checks"].extend(["offline_csv", "json_schema_error", "json_input_error"])
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
