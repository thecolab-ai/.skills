#!/usr/bin/env python3
"""Exercise the two-page sample and live Lotterywest register."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
PAGES = json.loads(FILE.read_text(encoding="utf-8"))


def invoke(*args, expected=0, pages=PAGES):
    with patch.object(cli, "SIZE", 2), patch.object(cli.nzfetch, "fetch_json", side_effect=pages) as fetch:
        data = cli.lookup(list(args) + ["--json"], date(2026, 12, 23))
    assert data.get("error", {}).get("code", 0) == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["results"] == []
    for i, call in enumerate(fetch.call_args_list, 1):
        assert f"&page={i}&" in call.args[0]
    return data


def fixtures():
    data = invoke("--region", "PILBARA")
    assert [r["amount_aud"] for r in data["results"]] == ["$12,345", "$20,000"]
    m = data["meta"]
    assert m["returned"] == 2 and m["total"] == 3 and m["paging_complete"]
    assert m["latest_data"] == "2026-09-03" and m["earliest_data"] == "2025-10-09"
    assert "stale" in m["notice"] and not m["partial"]
    print("[PASS] fixture: multiple locations, paging, amounts and date range")


def main():
    fixtures()
    data = cli.lookup(["--json"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live:", data["error"]["message"])
        return
    assert data["results"] and data["meta"]["paging_complete"], data.get("error")
    print("[PASS] live:", len(data["results"]), "rows across", data["meta"]["pages"], "pages")


if __name__ == "__main__":
    main()
