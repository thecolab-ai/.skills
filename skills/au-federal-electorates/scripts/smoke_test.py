#!/usr/bin/env python3
"""Check one Digital Atlas response offline and one live point."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

POINT = ["find", "--point", "151.2153", "-33.8568"]


def sample(key):
    path = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / (key + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[sample(k) for k in ("layer", "count", "sydney")]):
        data = cli.run(POINT)
    assert data["results"] == [{"division": "Sydney", "area_sqkm": 44.69}]
    assert data["meta"]["latest_data"] == "2025-03"


def main():
    check_fixture()
    print("[PASS] fixture: edition, intersection and area")
    data = cli.run(POINT)
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"][0]["division"] == "Sydney" and data["meta"]["total"] == 1
    print("[PASS] live:", data["results"][0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
