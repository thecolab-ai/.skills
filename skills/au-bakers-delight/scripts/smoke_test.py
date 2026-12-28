#!/usr/bin/env python3
"""Check a trimmed panel offline and one public loaf live."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["nutrition", "example-roll", "--json"]


def check_fixture():
    doc = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli, "fetch", side_effect=[doc["index"], doc["products"], doc["page"]]):
        search = cli.request(["search", "roll", "--json"])
        assert search["meta"]["total"] == 1 and search["results"][0]["slug"] == "example-roll"
        row, = cli.request(ARGS)["results"]
        assert row["serving_size"] == "50g (1 roll)" and row["omitted_nutrients"] == []
        assert row["additional_nutrients"][0]["nutrient"] == "- Trans"
        assert row["nutrients"][3]["per_serve"] == "<0.1g"
        assert row["nutrients"][-1] == dict(nutrient="Sodium", per_serve="175mg", per_100g="350mg")
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: search and nutrition columns")
    data = cli.request(["nutrition", "white-flour-loaf", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    row, = data["results"]
    assert row["product"] and len(row["nutrients"]) == 8
    print("[PASS] live", row["product"], row["serving_size"], row["nutrients"][0]["per_serve"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
