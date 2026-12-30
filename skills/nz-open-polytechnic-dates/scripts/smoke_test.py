#!/usr/bin/env python3
"""Check a trimmed quarter and the latest published calendar."""
from datetime import datetime
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/quarter.html").read_text()


def fixture():
    rows = cli.parse(BODY)
    assert len(rows) == 4 and rows[0]["duration_weeks"] == 8
    assert rows[1]["withdraw_with_refund_by"] == "2027-02-07"
    assert rows[1]["withdraw_without_refund_by"] == "2027-03-18"


def main():
    fixture()
    print("[PASS] fixture two durations and monthly headers")
    try:
        page = cli.nzfetch.fetch_text(cli.URL, allowed_hosts=[cli.HOST], timeout=15, max_bytes=2000000)
    except cli.nzfetch.FetchError as exc:
        skip = not isinstance(exc, cli.nzfetch.UnexpectedReply)
        print("[SKIP]" if skip else "[FAIL]", exc)
        return 0 if skip else 1
    skipped = []
    rows = cli.parse(page, empty=[], skipped=skipped)
    if not rows:
        assert not skipped
        print("[PASS] live calendar with no listed starts")
        return
    assert max(r["end"] for r in rows) >= datetime.now(cli.NZ).date().isoformat()
    print("[PASS] live calendar", len(rows), rows[0]["start"], rows[-1]["start"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
