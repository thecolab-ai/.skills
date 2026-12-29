#!/usr/bin/env python3
"""Check both Massey tuition pages."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        rows, meta = cli.parse(SAMPLE, "domestic")
    assert len(rows) == 3 and not meta["partial"]
    assert rows[0]["fee_year"] == "2026" and rows[0]["credits_and_courses"] == "60 credits"
    assert rows[1]["fee_year"] == "2027" and "180 credits" in rows[1]["estimate_nzd"]
    assert rows[1]["table_footnote"] == "*See credit load"
    assert rows[2]["estimate_nzd"] == "$5,200 for overseas study"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    for group in ("domestic", "international"):
        try:
            page = cli.nzfetch.fetch_text(cli.BASE.format(group), allowed_hosts={cli.HOST},
                                          timeout=15, max_bytes=2000000)
            rows, info = cli.parse(page, group)
            assert any(r["length_of_study"] for r in rows) and any(not r["length_of_study"] for r in rows)
            print("[PASS] live", group, len(rows), info["fee_years"], info["warnings"], info["skipped"][:4])
        except cli.nzfetch.FetchError as exc:
            print(f"[SKIP] network error: {exc}")
