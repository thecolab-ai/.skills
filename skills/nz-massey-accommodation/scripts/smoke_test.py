#!/usr/bin/env python3
"""Check reduced Manawatū tables and one live campus."""
from pathlib import Path
from unittest.mock import patch
from datetime import datetime

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/compare.html").read_text()
URL = cli.ROOT + cli.CAMPUSES["manawatu"] + "/"


def check_fixture():
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)):
        rows, meta = cli.parse(SAMPLE, URL)
    assert not meta["partial"] and meta["campus_terms"][1]["duration"] == "19 weeks"
    assert rows[0]["full_year_nzd"] == "$12,200" and rows[0]["beds"] == 52
    assert rows[1]["hall"] == "Egmont Court" and rows[1]["full_year_nzd"] == "$11,200/$18,800"
    assert rows[1]["catering"] == "Catered & self-catered"
    assert "deposit" in meta["cost_note"] and "domestic" in meta["payment_options"][1]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture full year charges and dated terms")
    try:
        rows, meta = cli.parse(cli.fetch_text(URL, **cli.HTTP), URL)
        assert rows and meta["campus_terms"] and meta["payment_options"], meta["skipped"]
        print("[PASS] live Manawatū", len(rows), "verified", meta["skipped_count"], "skipped")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
