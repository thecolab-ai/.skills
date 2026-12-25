#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    check_fixture()
    from smoke_test import FIXTURES, invoke, patch, cli
    old = (FIXTURES / "schedule.html").read_text().replace("2026", "2024").replace("DATE", "1 July 2000")
    with patch.object(cli.nzfetch, "fetch_text", return_value=old):
        code, data = invoke("--search", "priórity")
        assert code == 0 and "366 days" in data["meta"]["warning"]
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
