#!/usr/bin/env python3
"""Audit the skill and exercise Brisbane clearways without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in exercise_fixtures()["meta"]["warning"]
        result["checks"].append("clearway_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
