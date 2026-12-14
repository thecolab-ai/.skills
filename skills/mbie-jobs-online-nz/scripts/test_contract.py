#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import os
import stat
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402

ENTRY_SCRIPTS = (
    "scripts/cli.py",
    "scripts/smoke_test.py",
    "scripts/test_contract.py",
)


def check_entry_script_modes(skill_dir: Path) -> list[str]:
    """Ensure skill entry scripts carry executable permissions (mode 0755)."""
    errors: list[str] = []
    for rel_path in ENTRY_SCRIPTS:
        path = skill_dir / rel_path
        if not path.is_file():
            errors.append(f"missing entry script: {rel_path}")
            continue
        mode = stat.S_IMODE(path.stat().st_mode)
        if not (os.access(path, os.X_OK) and (mode & stat.S_IXUSR)):
            errors.append(f"{rel_path} must be executable (0755), found {mode:04o}")
    return errors


def main() -> int:
    result = audit_skill(SKILL_DIR)
    mode_errors = check_entry_script_modes(SKILL_DIR)
    result["errors"].extend(mode_errors)
    result["checks"].append("entry_script_modes")
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
