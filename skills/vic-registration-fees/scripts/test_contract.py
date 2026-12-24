#!/usr/bin/env python3
"""Audit the skill and exercise VicRoads fee summaries without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("fee_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    from smoke_test import cli, fixture, patch
    with patch.object(cli.nzfetch, "fetch_text", return_value=fixture().replace("2026", "2020")):
        assert "Stale" in cli.lookup("passenger")["meta"]["warning"]
    raise SystemExit(main())
