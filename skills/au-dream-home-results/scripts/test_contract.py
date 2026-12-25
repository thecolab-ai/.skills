#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    # Exercise all date and paging checks without system or packaged tzdata.
    subprocess.run(
        [sys.executable, "-S", "-c", "from smoke_test import check_fixture; check_fixture()"],
        cwd=Path(__file__).resolve().parent, env={**os.environ, "PYTHONTZPATH": ""}, check=True,
    )
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
