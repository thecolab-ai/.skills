#!/usr/bin/env python3
"""Check Timbecon product and a single live request."""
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


SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
SEARCH = json.dumps({"resources": SAMPLE["resources"]})
PRODUCT = json.dumps(SAMPLE["product"])


def fixture_checks():
    with patch.object(cli, "get", side_effect=[SEARCH, PRODUCT, PAGE]):
        code, doc = run("n-813219")
        meta = doc["meta"]
        assert not code and meta["total"] == 3 and meta["latest_data"] is None
        assert meta["price_aud"] == "82.90" and meta["online_available"]
        assert meta["option"] == "19.0mm (3/4in)" and meta["source_url"].endswith("?variant=45922863874215")
        assert doc["results"][0]["displayed_quantity"] == "10+"
        assert doc["results"][2] == dict(branch="Canning Vale, WA", displayed_quantity="0")


def main():
    fixture_checks()
    print("[PASS] fixture: exact option, price, online and local counts")
    code, doc = run("CPC-100")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["sku"] == "CPC-100" and len(doc["results"]) == 3
    print("[PASS] live CPC-100", doc["meta"]["price_aud"], "AUD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
