#!/usr/bin/env python3
"""Check listing shape and fetch the two full Transperth tables."""
from pathlib import Path

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/list.html").read_text(encoding="utf-8")


def fixtures():
    rows, counts = cli.parse(PAGE)
    assert sum(counts.values()) == 3 and len(rows) == 2
    assert rows[0]["start"] == "Mon 22 Feb"
    assert rows[1]["until"] is None and rows[1]["categories"] == list(cli.SECTIONS)
    print("[PASS] fixture duplicate and missing end date")


if __name__ == "__main__":
    fixtures()
    try:
        page = cli.nzfetch.fetch_text(cli.URL, timeout=12, allowed_hosts={"www.transperth.wa.gov.au"})
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        notices, totals = cli.parse(page)
        assert len(totals) == 2 and notices[0]["services"]
        print("[PASS] live", len(notices), "unique notices", totals)
