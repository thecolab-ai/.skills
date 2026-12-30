#!/usr/bin/env python3
"""Check the trimmed fixture and one public calendar."""
from pathlib import Path
import cli

if __name__ == "__main__":
    fixture = Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html"
    _, rows = cli.parse(fixture.read_text(encoding="utf-8"))
    assert len(rows) == 3 and rows[2]["case_number"] is None
    print("[PASS] shared heading and number conflict")
    code = cli.main([])
    if code in (4, 5):
        print("[SKIP] calendar unavailable")
    elif code:
        raise SystemExit(code)
    else:
        print("[PASS] live calendar")
