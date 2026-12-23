#!/usr/bin/env python3
"""Deterministic contract and parser tests. No network."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import test_parsers  # noqa: E402


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if not test_parsers.passed():
        result["ok"] = False
        result["errors"].append("parser tests failed")
    result["checks"].append("parser_tests")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
