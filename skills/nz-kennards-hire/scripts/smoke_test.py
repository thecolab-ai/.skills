#!/usr/bin/env python3
"""Check Kennards NZ branch and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "branch.html").read_text()
LINKS = (FIXTURES / "links.xml").read_text()


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.ROOT)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[LINKS, PAGE]):
        code, doc = run("search", "Taupō")
        assert not code and doc["meta"]["branch_links"] == 2 and doc["meta"]["paging_complete"]
        assert doc["results"] == [dict(slug="taupo", url=cli.STORES + "taupo")]
        code, doc = run("hours", "taupo")
        assert not code and doc["meta"]["latest_data"] is None
        row, = doc["results"]
        assert "NZ 0110" in row["address"] and len(row["weekly"]) == 7
        assert row["general_hire"] and not row["specialist"] and row["phone"] == "000"
        assert row["weekly"]["Sunday"] == "Closed"
        assert row["holiday_notices"] == [dict(date="2026-12-25", notice="Christmas Day: Closed")]


def main():
    fixture_checks()
    print("[PASS] fixture: links, weekly hours and dated closures")
    code, doc = run("hours", "wellington-city")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert "Wellington" in doc["results"][0]["address"] and len(doc["results"][0]["weekly"]) == 7
    print("[PASS] live Wellington, seven weekday labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
