#!/usr/bin/env python3
"""Check Westinghouse product and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/product.html").read_text()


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


MAP = (Path(__file__).resolve().parents[1] / "tests/fixtures/sitemap.xml").read_text()
ITEM = "WSF6602WC"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[MAP, PAGE, MAP]):
        code, doc = run(ITEM.lower())
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["results"][0]["value"] == "845 mm" and doc["meta"]["total"] == 4
        assert doc["results"][-1] == dict(label="Height adjustment (mm)", value="20")
        assert doc["meta"]["model"] == ITEM and doc["meta"]["sitemap_modified"].endswith("+00:00")
        code, doc = run("wbe", "--list")
        assert not code and doc["results"][0]["model"] == "WBE5300SC-R" and doc["meta"]["indexed_models"] == 4


def main():
    fixture_checks()
    print("[PASS] fixture: appliance dimensions and model links")
    code, doc = run("WVE613DSCA")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["model"] == "WVE613DSCA" and len(doc["results"]) >= 3
    print("[PASS] live WVE613DSCA", len(doc["results"]), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
