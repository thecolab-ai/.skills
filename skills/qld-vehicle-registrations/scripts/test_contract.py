#!/usr/bin/env python3
"""Offline repository and FuelWatch contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from unittest.mock import patch
    import cli
    with patch.object(cli.time, "sleep") as pause:
        result = audit_skill(Path(__file__).resolve().parents[1])
        fixtures()
        print(json.dumps(result))
        pause.assert_any_call(10)
    raise SystemExit(0 if result["ok"] else 1)
