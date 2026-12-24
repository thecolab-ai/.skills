#!/usr/bin/env python3
"""Check Merlo price and online availability on fixtures and live data."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
END = {"products": []}


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 10, 11, tzinfo=tz)


def sample(*args, pages=(PAGE, END)):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_json", side_effect=pages):
        return cli.lookup(args)


def fixtures():
    d = sample()
    assert d["meta"]["latest_data"] is None and d["meta"]["total"] == 2
    bag, tin = d["results"]
    assert bag["available_online"] is True and bag["price_aud"] == "45.50"
    assert tin["available_online"] is False and tin["url"].endswith("/example?variant=202")
    assert sample("exAMple", "--pack", "200g tin", "--grind", "plunger")["results"] == [tin]
    assert sample("--grind", "whole")["results"] == [bag]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture pack, grind, price, unavailable variant and update offsets")
    data = cli.lookup(["--grind", "Whole Beans"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["paging_complete"] and m["returned"] and m["latest_data"] is None
        assert all(r["price_aud"] and "whole beans" in r["grind"].casefold() for r in data["results"])
        print("[PASS] live whole beans", m["returned"], "partial", m["partial"])
