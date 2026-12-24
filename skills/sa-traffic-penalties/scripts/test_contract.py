#!/usr/bin/env python3
"""Audit the skill and exercise South Australian traffic tables without network access."""
import json
import cli
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("penalty_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
