#!/usr/bin/env python3
"""Check Australian Computer Traders refurbished laptops and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/page.html").read_text()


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


ITEM = "dell"


def fixture_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        r, = doc["results"]
        assert r["grade"] == "Grade B" and r["price"] == "1130.00" and r["was"] == "1394.00"
        assert r["sku"] == "SKU-1-B" and '14"' in r["title"] and doc["meta"]["paging_finished"]


def main():
    fixture_checks()
    print("[PASS] fixture: laptop price and grade")
    code, doc = run("dell")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    print("[PASS] live", len(doc["results"]), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
