#!/usr/bin/env python3
"""Check reduced directory and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/stores.html").read_text()


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run()
        assert not code and doc["meta"]["directory_total"] == 3 and doc["meta"]["latest_data"] is None
        nsw, tas, wa = doc["results"]
        assert nsw["closure_notice"].endswith("18 January 2027") and nsw["hours"]["saturday"] == "Closed"
        assert nsw["dated_closures"] == ["23 Dec 2026 - 18 Jan 2027 Holiday Period Closure"]
        assert tas["hours"] is None and tas["closure_notice"] == "Closed for renovations"
        assert wa["timezone"] == "Australia/Perth" and wa["hours"]["saturday"] == "9:30am - 1pm"
        assert wa["dated_closures"] == ["01 Jan 2027 New Year’s Day"]
        assert run("6021", "--state", "wa")[1]["results"] == [wa]


def main():
    fixture_checks()
    print("[PASS] fixture: holiday range, renovation and regular hours")
    code, doc = run()
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert len({r["state"] for r in doc["results"]}) >= 5 and any(r["hours"] for r in doc["results"])
    print("[PASS] live directory", doc["meta"]["total"], "stores")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
