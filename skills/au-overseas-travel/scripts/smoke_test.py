#!/usr/bin/env python3
"""Check ten published ABS short-term travel tables in one response."""
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/short-term.html"
    page = path.read_text(encoding="utf-8")
    rows, _ = cli.parse_page(page, "visitors", "NT", date(2026, 12, 23))
    assert len(rows) == 10 and rows[3]["country"] == "China" and rows[3]["trips"]["2026-10"] == 300
    assert rows[3]["footnote"] == "Excludes SARs and Taiwan."
    return page


def main():
    check_fixtures()
    print("[PASS] fixture state and China coverage")
    try:
        page = cli.nzfetch.fetch_text(cli.URL, timeout=10, max_bytes=2_000_000, allowed_hosts={"www.abs.gov.au"})
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
        return 0
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    for flow, state in [("visitors", code) for code in cli.AREAS] + [("returns", "AU")]:
        rows, notes = cli.parse_page(page, flow, state, today)
        assert len(rows) == 10 and rows[0]["trips"][notes["latest_data"]] > 0
    print("[PASS] live ABS top tens", notes["latest_data"], "nine visitor tables and resident returns")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
