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

    def reply(posts, total=None, pages=None, link=None, **extra):
        total = len(posts) if total is None else total
        pages = (total + 99) // 100 if pages is None else pages
        link = '<https://www.frugalfeeds.com.au/>; rel="next"' if pages > 1 and link is None else link
        return dict(body=posts, status=200, headers={"X-WP-Total": total, "X-WP-TotalPages": pages, "Link": link}, **extra)

    def invoke(response, *args, code=0):
        if isinstance(response, list):
            response = reply(response)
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
    assert "Current offers are unknown" in empty["meta"]["note"]
    # A category with no posts at all looks the same as one that was removed.
    invoke([], code=6)
    # Old posts from another category do not show that this one had a quiet week.
    invoke([dict(old, categories=[11])], code=6)
    assert len(invoke([a, b])["results"]) == 2
    many = [dict(old, id=n + 1, link=old["link"].replace("example-old", f"old-{n}")) for n in range(100)]
    assert invoke(reply(many, total=250))["results"] == []
    recent = [dict(a, id=n + 1, link=a["link"].replace("example-one", f"new-{n}")) for n in range(100)]
    invoke(reply(recent, total=250), code=6)
    for broken in (reply([], total=3), reply([old], total=2), reply(many, total=250, link=""), reply([old], pages=2),
                   reply([], error="unavailable"), dict(reply([]), status=500), dict(reply([]), headers={}), {"body": []}):
        invoke(broken, code=6)
    from contract_test import assert_empty_text
    with patch.object(cli.nzfetch, "fetch_json", return_value=reply([dict(old, date_gmt="2020-01-02T10:00:00", modified_gmt="2020-01-02T10:00:00")])):
        assert_empty_text(cli.main, ["recent"], "Current offers are unknown")
    for posts in ([b, a, old], [a, a, old], [None, old], {}):
        invoke(posts, code=6)
    for change in (dict(title={}), dict(title={"rendered": " "}), dict(categories=[11]),
                   dict(date_gmt=""), dict(modified_gmt="2027-01-02T10:00:00"), dict(link="bad")):
        invoke([dict(a, **change), b, old], code=6)
    invoke({"status": 429, "body": {"message": "Rate limit exceeded"}}, code=4)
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
