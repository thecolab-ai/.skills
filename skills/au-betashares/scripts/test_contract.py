#!/usr/bin/env python3
"""Offline repository and Betashares contracts."""
import json
import cli
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from unittest.mock import patch
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = "\n".join(json.loads(sample.read_text())["lines"]).replace("2026", "2024")
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        assert "62 days" in cli.lookup(["X123"])["meta"]["return_basis"]
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
