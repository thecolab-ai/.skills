#!/usr/bin/env python3
"""Check the daily station roster and one live WaterConnect response."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/levels.json").read_text()
NOW = datetime.fromisoformat("2026-12-23T12:15:00+10:30")


def fixture():
    day, rows = cli.parse(PAGE, NOW)
    assert day == NOW.date() and len(rows) == 30
    by_name = {r["station"]: r for r in rows}
    assert by_name["Lock 6 upstream"]["level_m_ahd"] == 19.33
    assert by_name["Lock 6 downstream"]["level_m_ahd"] == 16.62
    assert by_name["Renmark Pump Station"]["reading"] == "blank in feed"
    assert by_name["Cadell"]["reading"] == "absent from feed"
    assert by_name["Lake Alexandrina"]["level_m_ahd"] == 0.75
    print("[PASS] fixture station fields, units and missing readings")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_stations"] == 30
    assert data["meta"]["latest_data"] and data["meta"]["reported_in_results"] > 0
    print("[PASS] live elevation feed and report date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
