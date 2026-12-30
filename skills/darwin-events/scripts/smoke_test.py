#!/usr/bin/env python3
"""Check council calendar markup and a live seven-day window."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/list.html").read_text()
FIRST, UNTIL = date(2027, 1, 7), date(2027, 1, 8)


def fixture():
    rows, more = cli.parse(PAGE, FIRST, UNTIL, 0)
    assert not more and len(rows) == 2
    assert rows[0]["address"] == "Example Library Darwin NT" and rows[0]["title"] == "Arts & crafts"
    assert rows[0]["start"] == "2027-01-07T10:00:00+09:30"
    assert rows[1]["listed_date"] == "2027-01-07" and rows[1]["start"] is rows[1]["end"] is None
    print("[PASS] fixture calendar date, address and mismatched session")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--days", "7", "--json"])
    data = json.loads(out.getvalue())
    if code:
        message = data["error"]["message"]
        marker = "SKIP" if code in (4, 5) or message.startswith("No matching council listings.") else "FAIL"
        print(f"[{marker}] {message}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_listings"]
    if not data["results"]:
        assert "No events listed" in data["meta"]["note"]
    assert data["meta"]["paging_complete"]
    print("[PASS] live council calendar", len(data["results"]), "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
