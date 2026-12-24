#!/usr/bin/env python3
"""Check a trimmed page and the current weekly listing."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    file = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(file.read_text())["page"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=page), \
            patch.object(cli, "local_day", return_value=date(2027, 1, 1)):
        data = cli.request(["--json"])
        assert data["meta"]["total"] == len(data["results"]) == 5
        windows = data["meta"]["periods"]["specials"]
        assert windows["online"]["start"] == "2026-12-21" and "note" in windows["online"]
        assert windows["in_store"]["end"] == "2027-01-03" and "note" not in windows["in_store"]
        assert "unknown" in data["meta"]["periods"]["bulk"]["note"]
        row, = cli.request(["chicken breast", "--section", "bulk"])["results"]
        assert row["price_aud"] == "130.00" and row["per"] == "carton" and "15 kg" in row["details"]
        assert data["results"][0]["price_aud"] == "4.99" and data["results"][0]["per"] == "kg"
        assert data["results"][2]["price_aud"] == "53.99" and data["results"][2]["per"] == "kg"
    return page


def main():
    check_fixture()
    print("[PASS] fixture: price basis, dates and filters")
    data = cli.request(["--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"]["message"])
        return 1
    assert {row["section"] for row in data["results"]} == set(cli.SECTIONS)
    print("[PASS] live", data["meta"]["total"], "price lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
