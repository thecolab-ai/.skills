#!/usr/bin/env python3
"""Check Freedom Australia store directory and a single live request."""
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


ITEM = "Example"


def fixture_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        assert doc["meta"]["directory_total"] == 2 and doc["meta"]["total"] == 1
        assert doc["results"][0]["collect_badge"].endswith("weekends")
        assert doc["results"][0]["service_links"] == ["decorator", "kitchens"]


def main():
    fixture_checks()
    print("[PASS] fixture: branch details and service links")
    code, doc = run("Aspley")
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
