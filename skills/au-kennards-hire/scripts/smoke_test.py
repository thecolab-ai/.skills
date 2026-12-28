#!/usr/bin/env python3
"""Check Kennards product and a single live request."""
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
    with patch.object(cli, "fetch", side_effect=[LINKS, PAGE]):
        code, doc = run("search", "Albury")
        assert not code and doc["meta"]["branch_links"] == 2 and doc["meta"]["paging_complete"]
        assert doc["results"] == [dict(slug="albury", url=cli.STORES + "albury")]
        code, doc = run("hours", "albury")
        assert not code and doc["meta"]["latest_data"] is None
        row, = doc["results"]
        assert "NSW 2640" in row["address"] and len(row["weekly"]) == 7
        assert row["weekly"]["Sunday"] == "Closed"
        assert row["holiday_notices"] == [dict(date="2026-12-25", notice="Christmas Day: Closed")]


def main():
    fixture_checks()
    print("[PASS] fixture: links, weekly hours and dated closures")
    code, doc = run("hours", "port-adelaide")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert "ADELAIDE" in doc["results"][0]["address"] and len(doc["results"][0]["weekly"]) == 7
    print("[PASS] live ADELAIDE, seven weekday labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
