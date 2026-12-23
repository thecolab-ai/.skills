#!/usr/bin/env python3
"""Check a trimmed government table and a live, unfiltered lookup."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/ferries.html").read_text()
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture():
    date, rows = cli.parse_page(PAGE, NOW)
    assert date == "2026-12-03T14:49:00+10:30" and len(rows) == 12
    by_name = {r["crossing"]: r for r in rows}
    assert by_name["Cadell"]["restrictions"] is None
    assert "18th December 2026" in by_name["Lyrup"]["restrictions"]
    assert by_name["Narrung"]["alternative_crossings"] == ["Downstream - via Meningie"]
    assert len(by_name["Mannum #1 downstream"]["alternative_crossings"]) == 3
    print("[PASS] fixture roster, dates, restrictions and alternatives")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_crossings"] == 12
    assert data["meta"]["latest_data"] and all(r["published_status"] for r in data["results"])
    print("[PASS] live ferry tables and status date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
