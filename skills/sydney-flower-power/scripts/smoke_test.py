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
    with patch.object(cli, "STORES", {"Ashtonfield", "Penrith"}), patch.object(
            cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run()
        assert not code and doc["meta"]["directory_total"] == 2 and doc["meta"]["latest_data"] is None
        first, second = doc["results"]
        assert first["landscape"] is None and second["landscape"] == "7am – 5:30pm"
        assert second["name"] == "Penrith" and second["garden_centre"] == "8:00am – 5:30pm"
        for query in ("2748", "penrith", "Orchard Hills"):
            assert run(query)[1]["results"] == [second]


def main():
    fixture_checks()
    print("[PASS] fixture: separate hours and branch lookup")
    code, doc = run()
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert len(doc["results"]) == 11 and doc["meta"]["timezone"] == "Australia/Sydney"
    print("[PASS] live directory", doc["meta"]["total"], "stores")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
