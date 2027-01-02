#!/usr/bin/env python3
"""Deterministic repository contract, then the offline source tests."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "lib"))

from contract_test import audit_skill  # noqa: E402


def main() -> int:
    result = audit_skill(HERE.parent)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    offline = subprocess.run([sys.executable, str(HERE / "test_offline.py"), "-q"], timeout=120, check=False)
    return 0 if result["ok"] and offline.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
