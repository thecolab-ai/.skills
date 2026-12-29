#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import cli
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    from unittest.mock import patch
    from smoke_test import FILE, invoke, date
    with patch.object(cli, "today", return_value=date(2026, 12, 25)), patch.object(
            cli.nzfetch, "fetch_text", return_value=FILE.read_text()):
        assert "marker is old" in invoke("--search", "Stáge")[1]["meta"]["notice"]
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
