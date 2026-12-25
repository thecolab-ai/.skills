#!/usr/bin/env python3
"""Check Battery World product and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/branch.html").read_text()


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


ITEM = "auburn"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["conflict_days"] == ["Saturday", "Sunday"]
        assert doc["meta"]["services"] == ["Battery Testing", "Battery Recycling *"]
        assert doc["meta"]["holiday_hours"][1]["displayed"] == "Closed"
        assert len(doc["results"]) == 7 and doc["results"][5]["structured_24h"] == "08:30 to 15:00"


def main():
    fixture_checks()
    print("[PASS] fixture: trading hours and services")
    code, doc = run("hobart")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["branch"] == "Battery World Hobart" and len(doc["results"]) == 7
    print("[PASS] live Hobart", doc["meta"]["total_services"], "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
