#!/usr/bin/env python3
"""Check Ozito Australia and a single live request."""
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


ITEM = "PXLMB-370"
FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
INDEX = (FIX / "index.xml").read_text()
MAP = (FIX / "map.xml").read_text()


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[INDEX, MAP, PAGE]), patch.object(cli, "MIN_MODELS", 1):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        assert doc["meta"]["warnings"] and doc["meta"]["downloads_url"] is None
        assert doc["results"][0]["value"] == "370mm" and doc["meta"]["total"] == 2
        assert doc["meta"]["sitemap_modified"].endswith("+01:00")


def main():
    fixture_checks()
    print("[PASS] fixture: model index and specifications")
    code, doc = run("PXLMB-335")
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
