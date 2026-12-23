#!/usr/bin/env python3
"""Exercise the RSS contract and one live TGA feed."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "market.xml").read_text()
    item = sample[sample.index("<item>"):sample.index("</item>")+7]
    rss = sample.replace(item, "".join(item.replace("sample-device", f"sample-{i}") for i in range(50)))
    url = cli.BASE + "/feeds/alert/market-actions.xml"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        fetch.return_value = rss.encode(), "application/rss+xml", url
        result = cli.run(["market", "CORRection", "--limit", "3"])
        assert result["meta"]["matches"] == 50 and len(result["results"]) == 3
        assert result["results"][0]["published"] == "2026-12-14T00:00:00+11:00"
        assert not result["meta"]["paging_complete"]
        assert cli.run(["market", "xyz"])["meta"]["warning"]
        for bad in (sample, rss[:-13], rss.replace("sample-49", "sample-0"),
                    rss.replace("pubDate", "modified"), rss.replace("2026", "2024"),
                    rss.replace("2026", "2028"), rss.replace("1100", "0000"),
                    rss.replace("Market actions", "Safety alerts"), rss.replace("www.tga.gov.au", "example.org")):
            fetch.return_value = bad.encode(), "application/rss+xml", url
            assert cli.run(["market"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(["market"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.run(["safety"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run(["safety"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    live = cli.run(["market", "--limit", "1"])
    assert "error" not in live, live.get("error")
    assert len(live["results"]) == 1 and live["meta"]["matches"] == 50
    print("PASS", live["meta"]["latest_data"], live["meta"]["matches"])
