#!/usr/bin/env python3
"""Deterministic repository contract and offline parser checks for this skill."""
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from fixture_checks import CHECKS  # noqa: E402


def check_json_error() -> None:
    cli = Path(__file__).with_name("cli.py")
    completed = subprocess.run([sys.executable, str(cli), "--no-such-option", "--json"], capture_output=True, text=True, timeout=20, check=False)
    payload = json.loads(completed.stdout)
    assert completed.returncode == 2 and payload["results"] == [] and payload["error"]["type"] == "invalid_input"
    assert payload["meta"]["source_url"] and payload["meta"]["publisher"] and payload["meta"]["retrieved_at"].endswith("Z")


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_json_error()
        result["checks"].append("json_errors")
        for check in CHECKS:
            check()
            result["checks"].append(check.__name__)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
