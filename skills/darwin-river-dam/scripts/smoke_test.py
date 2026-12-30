#!/usr/bin/env python3
"""Check dam chart shape and a live read."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/dam.html").read_text()
NOW = datetime(2026, 3, 7, 9, tzinfo=cli.ACST)


def fixture():
    levels, alerts, skipped, incomplete = cli.parse(PAGE, NOW.date())
    assert not skipped and not incomplete and len(levels) == 5 and levels[NOW.date()] == ["102.50"]
    assert alerts == ["Example notice Maintenance & testing"]
    print("[PASS] fixture dam dates, percentage and alert")


if __name__ == "__main__":
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        raise SystemExit(int(code not in (4, 5)))
    row, = data["results"]
    assert row["date"] == data["meta"]["latest_data"] and row["published_percentages"]
    print("[PASS] live Darwin River Dam", row["date"], data["meta"]["listed_dates"], "dates")
