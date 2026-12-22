#!/usr/bin/env python3
"""Parser fixtures, then one bounded live probe that tolerates a blocked network."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
FIXTURES = SCRIPTS.parent / "tests" / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import cli  # noqa: E402


def main() -> int:
    total, rows = cli.parse_listing((FIXTURES / "human-rights.html").read_text(encoding="utf-8"), cli.SOURCE_URL)
    assert total == len(rows) == 3, (total, rows)
    assert cli.make_record(rows[0], "human-rights")["decision_date"] == "2026-12-11"
    print("[PASS] fixture decision listing parses titles, dates and links")

    command = [sys.executable, str(SCRIPTS / "cli.py"), "latest", "human-rights", "--limit", "3", "--json"]
    run = subprocess.run(command, capture_output=True, text=True, timeout=130)
    payload = json.loads(run.stdout)
    if run.returncode in {4, 5}:
        print(f"[SKIP] decision finder blocked or unavailable: {payload['error']['message'][:160]}")
        return 0
    assert run.returncode == 0, payload
    assert len(payload["results"]) == 3 and payload["meta"]["site_total"] > 500, payload["meta"]
    assert all(row["pdf_url"].startswith("https://www.justice.govt.nz/") for row in payload["results"])
    print("[PASS] live newest Human Rights Review Tribunal decisions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
