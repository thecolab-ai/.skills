#!/usr/bin/env python3
"""Offline headline and coverage checks."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    # The publisher disallows explicit orderby parameters in robots.txt.
    assert "orderby=" not in cli.URL
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    now = datetime(2026, 3, 8, 10, 2, tzinfo=timezone.utc)

    def invoke(response, *args, code=0):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[response]):
            data = cli.lookup(["recent", *args, "--json"], now=now)
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and data["results"] == []
        return data

    listing = invoke(sample)
    first, second = listing["results"]
    assert second["published_at"] == listing["meta"]["window_start"]
    assert first["modified_at"] == listing["meta"]["window_end"]
    assert first["headline"] == "Example’s $8 Chips & Drink Today Only"
    assert invoke(sample, "EXAMPLE'S")["results"] == [first]
    assert invoke(sample, "app")["results"] == [second]
    for query in (" ", "Old", "zzz"):
        invoke(sample, query, code=2)
    a, b, old = sample
    empty = invoke([old])
    assert empty["results"] == [] and "No Deals posts listed" in empty["meta"]["note"]
    for posts in ([], [a, b], [b, a, old], [a, a, old], [None, old], {}):
        invoke(posts, code=6)
    for change in (dict(title={}), dict(title={"rendered": " "}), dict(categories=[11]),
                   dict(date_gmt=""), dict(modified_gmt="2027-01-02T10:00:00"), dict(link="bad")):
        invoke([dict(a, **change), b, old], code=6)
    invoke(cli.nzfetch.Blocked("blocked"), code=4)
    invoke(cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="8"), code=4)
    assert limited["error"]["retry_after"] == "8"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
        result["checks"].extend(["headlines", "filters", "window", "coverage", "outages"])
        result["fixture_assertions"] = 5
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
