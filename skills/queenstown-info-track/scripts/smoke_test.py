#!/usr/bin/env python3
"""Check marked times, fare pairs and a live route."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

LINES = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = "\n".join(LINES)


def check(*args, page=PAGE, code=0, today="2026-12-23"):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(today)):
        d = cli.lookup(args)
    assert d.get("error", {}).get("code", 0) == code, d
    assert d["meta"]["source_url"] == cli.URL and d["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not d["results"]
    return d


def fixtures():
    d = check()
    m = d["meta"]
    assert m["verified_routes"] == m["total_routes"] == m["returned"] == 6 and not m["partial"]
    assert m["valid_until"] == "2027-05-01" and "vehicle change" in m["conditions"]
    assert d["results"][-1]["services"]["Service 1"].endswith("^ – Stopover GY")
    row, = check("--from", "glenorchy", "--to", "DART")["results"]
    assert row["adult_child_nzd"] == "$56/35" and row["services"]["Service 2"] == "12:00^ - 14:10"
    assert row["services"]["Service 1"] == "—"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    d = cli.lookup(["--from", "Queenstown", "--to", "Routeburn"])
    if d.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", d["error"]["message"])
    else:
        assert d["results"] and not d["meta"]["partial"], d.get("error", d["meta"])
        print("[PASS] live", d["meta"]["verified_routes"], "routes through", d["meta"]["valid_until"])
