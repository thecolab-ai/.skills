#!/usr/bin/env python3
"""Check both selling bases offline and one live category."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    file = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(file.read_text())["page"]
    with patch.object(cli, "fetch_text", return_value=page):
        data = cli.request(["rice", "--json"])
        first, second = data["results"]
        assert first["per"] == "100g" and first["price_aud"] == "1.31"
        assert first["weight_options"][0] == dict(weight="250g", price_aud="3.28")
        assert second["per"] == "item" and not second["weight_options"] and second["price_aud"] == "15.95"
        assert cli.request(["rice", "rice bag"])["results"] == [second]
    return page


def main():
    check_fixture()
    print("[PASS] fixture: weight options and fixed pack")
    data = cli.request(["seeds", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"])
    assert not data["results"] or any(r["weight_options"] for r in data["results"])
    print("[PASS] live", data["meta"]["total"], "seed listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
