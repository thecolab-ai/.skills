#!/usr/bin/env python3
"""Deterministic repository contract test for nzta-highway-info."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
audit_skill = importlib.import_module("contract_test").audit_skill


def main() -> int:
    result = audit_skill(SKILL_DIR)
    completed = subprocess.run(
        [sys.executable, "-B", str(SKILL_DIR / "scripts" / "test_cli.py")],
        cwd=SKILL_DIR,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    result["checks"].append("unit_tests")
    ran_count = sum(1 for line in (completed.stderr + "\n" + completed.stdout).splitlines() if line.strip().endswith("... ok"))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + ran_count
    if completed.returncode != 0:
        detail = (completed.stderr + "\n" + completed.stdout).strip()
        result["errors"].append(f"scripts/test_cli.py failed: {detail[-800:]}")
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
