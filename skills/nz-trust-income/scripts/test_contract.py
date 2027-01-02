#!/usr/bin/env python3
"""Deterministic contract test: repository rules, then every fixture check offline."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from checks import CHECKS  # noqa: E402


def fixture_checks() -> list[str]:
    for check in CHECKS:
        check()
    return [check.__name__ for check in CHECKS]


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        result["checks"].extend(fixture_checks())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
