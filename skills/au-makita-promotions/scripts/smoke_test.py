#!/usr/bin/env python3
"""Check Makita promotions and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/offers.html").read_text()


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
        code, doc = run()
        assert not code and doc["meta"]["latest_data"] == "2025-01-14T01:34:11Z"
        first, second = doc["results"]
        assert first["models"] == ["DK0248G201", "DK0114G209"]
        assert first["promotion_start"] == "2026-10-01" and second["promotion_start"] == "2026-09-01"
        assert second["promotion_end"] == "2027-01-31" and second["final_claim_date"] == "2027-02-15"
        assert second["banner_url"].endswith("202609a-banner-002.jpg")
        code, doc = run("--model", "lm002gt203")
        assert not code and doc["results"] == [second] and doc["meta"]["total"] == 2


def main():
    fixture_checks()
    print("[PASS] fixture: model groups, promotion dates and claim deadlines")
    code, doc = run()
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["results"] and all(r["models"] and r["final_claim_date"] for r in doc["results"])
    print("[PASS] live", len(doc["results"]), "promotion cards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
