#!/usr/bin/env python3
"""Check directory and profile markup offline, then one public trader."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
INDEX = (SKILL / "tests/fixtures/directory.html").read_text()
PROFILE = (SKILL / "tests/fixtures/profile.html").read_text()


def fixture():
    date, rows = cli.parse_index(INDEX)
    assert date.startswith("2025-11") and len(rows) == 2
    assert len(rows["example"]["categories"]) == 2
    updated, trader = cli.parse_profile(PROFILE, rows["test-cafe"])
    assert updated.startswith("2025-12") and trader["stall"] == "WR7"
    assert trader["weekly_hours"]["Monday"] == "Closed"
    assert trader["weekly_hours"]["Tuesday"] == "7:00am – 5:30pm"
    print("[PASS] fixture directory, profile, dates and stall-specific hours")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--trader", "big-table", "--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert data["meta"]["total_indexed"] > 12 and data["meta"]["latest_data"]
    row, = data["results"]
    assert row["stall"] and len(row["weekly_hours"]) == 7
    print("[PASS] live market index, stall and weekly hours")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
