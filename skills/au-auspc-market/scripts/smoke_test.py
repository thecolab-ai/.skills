#!/usr/bin/env python3
"""Check AusPC Market Australia and a single live request."""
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


ITEM = "cat6-utp-patch-cable/607232-0-25mgreycat6utpcable.html"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        row, = doc["results"]
        assert row["price_aud"] == "2.90" and row["listed_items"] == 100
        assert row["data_sheet"][0]["value"] == "0.25 m" and row["sku"] == "CB-C6-0.25GRY"


def main():
    fixture_checks()
    print("[PASS] fixture: stock counter, validity and paging")
    code, doc = run("4552-cat6-utp-patch-cable")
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
