#!/usr/bin/env python3
"""Read the stored page, then the live one."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/timeframes.html").read_text(encoding="utf-8")
UNITS = {"working day", "business day", "calendar day", "day", "week", "month", "year"}


def fixture() -> None:
    page = cli.ewrb.empty_page.read(SAMPLE)
    rows, unread, notes = cli.read(page)
    assert not unread and len(rows) == 9
    assert [(r["amount"], r["unit"]) for r in rows] == [
        (30, "working days"), (40, "working days"), (40, "working days"), (20, "working days"), (40, "working days"),
        (16, "weeks"), (40, "working days"), (35, "working days"), (1, "month")]
    assert rows[5]["full_text"].startswith("16 weeks once all required paperwork") and "assessment ready" in rows[5]["full_text"]
    assert any("up to 10 working days longer" in note for note in notes)
    assert cli.ewrb.changed(page) == "2026-11-10T12:29:59+13:00"


def main() -> int:
    fixture()
    print("[PASS] fixture: nine published times, their units and the postal delay")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP] live" if skip else "[FAIL] live", f"exit {data['error']['code']}: {data['error']['message']}")
        return 0 if skip else 1
    rows = data["results"]
    assert rows and data["meta"]["returned"] + data["meta"]["skipped_count"] == data["meta"]["total_published"]
    assert all(row["amount"] > 0 and row["unit"].rstrip("s") in UNITS and row["application"] for row in rows)
    print(f"[PASS] live: {len(rows)} published processing times, page modified {data['meta'].get('latest_data', 'unknown')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
