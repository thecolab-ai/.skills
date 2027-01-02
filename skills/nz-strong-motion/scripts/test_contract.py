#!/usr/bin/env python3
"""Offline contract and parser tests."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

from contract_test import audit_skill  # noqa: E402
import test_cli  # noqa: E402


def check_json_error() -> None:
    cli = Path(__file__).with_name("cli.py")
    done = subprocess.run([sys.executable, str(cli), "--thecolab-invalid-option", "--json"], capture_output=True, text=True, timeout=10, check=False)
    assert done.returncode == 2 and not done.stderr, done.stderr
    payload = json.loads(done.stdout)
    assert payload["results"] == [] and payload["error"]["type"] == "invalid_input"
    assert payload["meta"]["source_url"] and payload["meta"]["publisher"] and payload["meta"]["retrieved_at"].endswith("Z")


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_json_error()
        outcome = unittest.TextTestRunner(stream=sys.stderr, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromModule(test_cli))
        if not outcome.wasSuccessful() or not outcome.testsRun:
            return 1
        result["checks"].extend(("json_errors", "offline_parser_tests"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
