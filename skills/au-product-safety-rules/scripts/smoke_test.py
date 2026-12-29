#!/usr/bin/env python3
"""Check trimmed and live ACCC search results."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = SAMPLE["data"]


def fixture(*args, page=PAGE):
    def fetch(url, **kwargs):
        assert kwargs["headers"]["X-Requested-With"] == "XMLHttpRequest"
        return json.dumps([dict(SAMPLE, data=page)]).encode(), "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        return cli.lookup(["standards", *args])


def check():
    data = fixture("--find", "CHOKING")
    row, = data["results"]
    assert row["title"] == "Toys containing magnets mandatory standard"
    assert row["hazards"] == ["Choking", "Internal injury"]
    assert data["meta"]["listed"] == 2 and not data["meta"]["partial"]
    assert fixture("--find", "sunglasses")["results"][0]["hazards"] == []


if __name__ == "__main__":
    check()
    print("[PASS] fixture ACCC standard titles and optional hazard fields")
    data = cli.lookup(["bans"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    else:
        assert data["meta"]["listed"] == len(data["results"]) > 0
        print("[PASS] live ACCC bans", len(data["results"]))
