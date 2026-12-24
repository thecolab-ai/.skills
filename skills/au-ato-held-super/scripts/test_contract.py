#!/usr/bin/env python3
"""Offline repository and ATO-held super contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from smoke_test import cli, patch, run
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(cli.nzfetch, "fetch_text", return_value=page):
        clock.now.return_value = cli.datetime(2028, 1, 1)
        assert "Stale" in run("2024")[1]["meta"]["warning"]
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
