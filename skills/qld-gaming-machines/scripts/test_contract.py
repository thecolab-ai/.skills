#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import cli
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from fixture_checks import check_fixtures  # noqa: E402


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_fixtures()
        result["checks"].extend(("provenance", "json_errors", "suppression", "whole_file"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    from unittest.mock import patch
    from types import SimpleNamespace
    with patch.object(cli.time, "sleep") as pause:
        sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/state.csv").read_text()
        with patch.object(cli, "download", return_value=(sample.replace("2026", "2024"), "fixture")):
            assert "three months old" in cli.search(SimpleNamespace(month="2024-11", lga=None, sa2=None))["meta"]["note"]
        assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
        assert not cli.plain(" ’ ")
        status = main()
        pause.assert_any_call(10)
    raise SystemExit(status)
