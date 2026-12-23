#!/usr/bin/env python3
"""Check reduced directory and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/store.html").read_text()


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
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run("Logan")
        assert not code and doc["meta"]["total_sections"] == 6 and doc["meta"]["latest_data"] is None
        assert doc["meta"]["timezone"] == "Australia/Brisbane" and not doc["meta"]["paging_complete"]
        store, collect, play, restaurant, closed, exceptions = doc["results"]
        assert len(store["entries"]) == 2 and play["entries"][0]["label"] == "Temporarily closed"
        assert closed["entries"][0]["label"] == "25/12/2020"
        assert exceptions["entries"][0]["detail"].endswith("Boxing Day")


def main():
    fixture_checks()
    print("[PASS] fixture: grouped weekdays, closure and dated exceptions")
    code, doc = run("marsden-park")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["store"] == "IKEA Marsden Park" and doc["results"]
    print("[PASS] live Marsden Park", doc["meta"]["total_sections"], "sections")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
