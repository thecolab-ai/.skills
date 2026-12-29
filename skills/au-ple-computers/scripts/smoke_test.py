#!/usr/bin/env python3
"""Check PLE product and a single live request."""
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


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run("ple-681265")
        assert not code and doc["meta"]["total_branches"] == 5 and doc["meta"]["latest_data"] is None
        assert doc["meta"]["price_aud"] == "99.00" and doc["meta"]["model_number"] == "HOE0020GL"
        assert doc["meta"]["delivery"] == "In stock" and doc["meta"]["paging_complete"]
        assert doc["results"][0]["click_and_collect"] == "Approx 1 business day"
        assert doc["results"][-1] == dict(state="VIC", branch="Dandenong", click_and_collect="Out of stock")


def main():
    fixture_checks()
    print("[PASS] fixture: PLE code, model, price, delivery and branches")
    code, doc = run("684256")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["ple_code"] == "PLE-684256" and len(doc["results"]) == 5
    print("[PASS] live 684256", doc["meta"]["price_aud"], "AUD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
