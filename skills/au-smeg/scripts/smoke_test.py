#!/usr/bin/env python3
"""Check Smeg Australia manuals and appliance specifications and a single live request."""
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


ITEM = "EXAMPLE"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        assert doc["meta"]["model"] == ITEM and doc["meta"]["documents"][0]["url"].endswith("/EXAMPLE/EN")
        assert doc["meta"]["total"] == 2 and doc["results"][0]["value"] == "60 cm"
        assert doc["results"][1]["section"] == "Logistic Information" and doc["results"][1]["value"] == "598 mm"


def main():
    fixture_checks()
    print("[PASS] fixture: model documents and specifications")
    code, doc = run("BLF03WHAU")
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
