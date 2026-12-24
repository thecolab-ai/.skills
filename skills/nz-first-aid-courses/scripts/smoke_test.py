#!/usr/bin/env python3
"""Check dates and sample the public course selector."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/course.html").read_text()
ARGS = ["--region", "WellingtonRegion", "--course", "comprehensive-first-aid"]


def fixture():
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        meta = {}
        rows = cli.listings(BODY, ARGS[1], ARGS[3], cli.options(BODY), meta)
    row, = rows
    assert row["start"] == "2027-02-04T09:00:00+13:00"
    assert row["end"] == "2027-02-05T15:30:00+13:00"
    assert meta["cost_nzd"] == "257.60"


def main():
    fixture()
    print("[PASS] fixture Kapiti two-day course")
    result = cli.run(["--region", "Canterbury", "--course", "first-aid-revalidation"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and result["meta"]["region"] == "Canterbury"
    print("[PASS] live Canterbury revalidation sessions", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
