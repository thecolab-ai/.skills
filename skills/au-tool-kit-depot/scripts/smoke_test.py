#!/usr/bin/env python3
"""Check deal cards and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/deals.html").read_text()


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
        code, doc = run("--page", "2")
        assert not code and doc["meta"]["page_total"] == 2 and doc["meta"]["latest_data"] is None
        assert doc["meta"]["total"] is None and doc["meta"]["paging_complete"]
        first, second = doc["results"]
        assert first["title"] == "Order In - Kit" and first["price_aud"] == "640.00" and first["label"] is None
        assert second["label"] == "Clearance" and second["was_aud"] == "1749.00" and second["sku"] == "MAR813201"


def main():
    fixture_checks()
    print("[PASS] fixture: guest price, clearance and final page")
    code, doc = run()
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["page"] == 1 and len(doc["results"]) == doc["meta"]["page_total"]
    print("[PASS] live deals", doc["meta"]["page_total"], "on page one")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
