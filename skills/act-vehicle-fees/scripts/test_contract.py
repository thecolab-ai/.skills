#!/usr/bin/env python3
"""Audit the skill and exercise ACT inspection and transfer fees without network access."""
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
        result["checks"].append("vehicle_fee_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    import cli
    from unittest.mock import patch
    from argparse import Namespace
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", cli.URLS["transfer"])), patch.object(
            cli, "parse", return_value=("2020-07-01", [{}], [], None, [])):
        result = cli.lookup("transfer")
        assert "Old schedule" in result["meta"]["warning"]

    raise SystemExit(main())
