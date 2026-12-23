#!/usr/bin/env python3
"""Check The Seed Collection response and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/seed.html").read_text()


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


ITEM = "lettuce-parris-island-cos"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["results"][0]["price_aud"] == "1.50"
        assert doc["results"][1]["sku"] == "Z5766_25g"
        assert doc["meta"]["sowing_months"]["Arid"] == cli.MONTHS[2:9]
        assert len(doc["results"]) == doc["meta"]["total_packets"] == 2


def main():
    fixture_checks()
    print("[PASS] fixture: packets and sowing months")
    code, doc = run("tomato-flowerball")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    print("[PASS] live", doc["meta"]["name"], len(doc["results"]), "pack options")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
