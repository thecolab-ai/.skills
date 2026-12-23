#!/usr/bin/env python3
"""Offline recall parser and error checks followed by one live feed read."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def invoke(source, argv, code=0):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=source,
                      side_effect=source if isinstance(source, Exception) else None) as fetch, redirect_stdout(out):
        assert cli.main([*argv, "--json"]) == code, out.getvalue()
        assert fetch.call_count <= 1
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == cli.OWNER
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def exercise_fixtures():
    feed = (FIXTURES / "feed.xml").read_text(encoding="utf-8")
    page = (FIXTURES / "notice.html").read_text(encoding="utf-8")
    notice = ["notice", "rec-006801"]
    data = invoke(page, notice)
    row = data["results"][0]
    assert row["affected_units"] == 411 and row["campaign"] == "6GGD2"
    assert row["number"] == "REC-006801" and row["year_range"] == "2026"
    assert data["meta"]["latest_data"] == "2026-12-15" and row["hazard"] == "Synthetic hazard"
    assert data["meta"]["source_url"].endswith("/rec-006801")
    print("[PASS] fixture notice identity, affected units, hazard and original date")
    listing = invoke(feed, ["recent", "--limit", "1"])
    meta = listing["meta"]
    assert meta["truncated"] and not meta["paging_complete"] and meta["total_matches"] == 2
    assert meta["latest_data"] == "2026-12-16T12:13:29+11:00" and "unknown" in meta["scope"]
    assert invoke(feed, ["recent", "--title", "hilux"])["results"][0]["number"] == row["number"]
    print("[PASS] fixture feed window, local title search, dates and partial coverage")
    for argv in (["notice", "../rec-006801"], ["recent", "--limit", "0"], ["recent", "--title", "absent"]):
        invoke(feed, argv, 2)
    for broken in (feed[:-10], feed.replace("guid", "other"), feed.replace("006804", "006801"),
                   feed.replace("</channel>", '<link rel="next"/></channel>'),
                   feed.replace("2026", "2099"), "<rss><channel/></rss>"):
        invoke(broken, ["recent"], 6)
    for broken in (page[:-10], page.replace("006801", "006802"), page.replace("-hazard", "-other"),
                   page.replace("411", "unknown"), page.replace("2026", "2099")):
        invoke(broken, notice, 6)
    print("[PASS] fixture unknown search, bad fields, duplicate IDs, wrong notice, date and truncation")
    invoke(cli.nzfetch.Blocked("blocked"), notice, 4)
    invoke(cli.nzfetch.FetchError("unavailable"), notice, 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), notice, 4)
    assert limited["error"]["retry_after"] == "30"
    print("[PASS] fixture outages and retry timing")


def main():
    exercise_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["recent", "--limit", "1", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live feed exit code {code}: {data['error']['message']}")
        return 0
    assert code == 0, data
    assert len(data["results"]) == 1 and data["results"][0]["url"].startswith(cli.ROOT)
    assert data["meta"]["feed_count"] > 0 and data["meta"]["latest_data"]
    print("[PASS] live RSS entry has a dated notice and official link")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
