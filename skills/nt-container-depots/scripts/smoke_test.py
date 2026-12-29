#!/usr/bin/env python3
"""Check historical listings, missing hours and one live directory."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/depots.html").read_text()
SECTIONS = {"Sample depots", cli.MOBILE, cli.SUSPENDED}


def fixture():
    with patch.object(cli, "SECTIONS", SECTIONS):
        updated, rows = cli.parse(PAGE, date(2026, 12, 23))
    assert updated.isoformat() == "2025-10-30" and len(rows) == 6
    assert "Saturday: Closed" in rows[0]["published_schedule"] and "omitted" not in str(rows)
    assert rows[1]["listing_note"] == "Coming soon" and rows[1]["published_schedule"] is None
    assert rows[2]["published_schedule"] is None and "2022" in rows[3]["published_schedule"]
    assert "travel conditions" in rows[3]["listing_note"]
    print("[PASS] fixture missing hours, mobile dates and conditions")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_listings"] >= 37
    assert all(r["location"] and r["current_service"] == "unknown" for r in data["results"])
    print(f"[PASS] live {len(data['results'])} listings dated {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
