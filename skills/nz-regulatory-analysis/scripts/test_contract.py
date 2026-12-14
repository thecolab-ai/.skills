#!/usr/bin/env python3
"""Deterministic repository contract test for nz-regulatory-analysis."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402


def main() -> int:
    result = audit_skill(SKILL_DIR)
    parser_test = SKILL_DIR / "tests" / "test_parser.py"
    completed = subprocess.run(
        [sys.executable, "-B", str(parser_test)],
        cwd=SKILL_DIR,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    result["checks"].append("parser_tests")
    passed = sum(1 for line in completed.stdout.splitlines() if line.startswith("[PASS]"))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + passed
    if completed.returncode != 0:
        detail = (completed.stdout + "\n" + completed.stderr).strip()
        result["errors"].append(f"tests/test_parser.py failed: {detail[-600:]}")
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
