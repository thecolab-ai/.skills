#!/usr/bin/env python3
"""Check reduced fixtures and one branch."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "hours.html").read_text()
XML = (FIXTURES / "links.xml").read_text()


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
    with patch.object(cli, "fetch", side_effect=[XML, XML, PAGE]):
        code, doc = run("search", "Box Hill", "--state", "vic")
        assert not code and doc["meta"]["total"] == 1 and doc["meta"]["candidate_links"] == 2
        assert doc["results"][0]["store_id"] == "s002" and doc["meta"]["latest_data"] == "2026-07-22"
        code, doc = run("hours", "s002")
        assert not code and doc["meta"]["latest_data"] is None
        row, = doc["results"]
        assert row["timezone"] == "Australia/Melbourne" and row["standard_hours"]["Sun"] == "Closed"
        assert row["standard_hours"]["Mon"] == "9:00am to 5:00pm"
        assert row["special_hours"][1]["date_label"] == "Friday, January 1"
        assert row["listed_services"] == ["Example service"]


def main():
    fixture_checks()
    print("[PASS] fixture: sitemap, branch, both holiday columns")
    code, doc = run("hours", "s002")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    row, = doc["results"]
    assert row["state"] == "VIC" and len(row["standard_hours"]) == 7
    print("[PASS] live sitemap and weekly hours", row["name"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
