#!/usr/bin/env python3
"""Check a trimmed index and one live city."""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/rounds.html"
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixtures():
    rows = cli.parse(SAMPLE.read_text(encoding="utf-8"), "melbourne", NOW)
    assert len(rows) == 3 and rows[0]["section"] == "current"
    assert rows[0]["closing"] == "Submissions close 3:00pm 31 December 2026 (AEDT)."
    assert rows[1]["closing"] is None
    assert rows[2]["section"] == "upcoming" and rows[2]["title"] == "Arts & culture"
    assert "midnight (end of day)" in rows[2]["closing"]
    print("[PASS] fixture: current, unknown deadline and upcoming round")


def main():
    fixtures()
    result = subprocess.run([sys.executable, cli.__file__, "perth", "--json"],
                            capture_output=True, text=True, timeout=50)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live:", data["error"]["message"])
        return 0
    assert result.returncode == 0, data.get("error")
    assert data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"]
    assert all(r["url"].startswith(cli.PORTALS["perth"][1]) for r in data["results"])
    print("[PASS] live: Perth round count and links")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
