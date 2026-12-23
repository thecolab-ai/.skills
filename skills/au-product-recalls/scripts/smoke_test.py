#!/usr/bin/env python3
"""Exercise trimmed RSS data, error handling and one live feed."""
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    data = (Path(__file__).resolve().parents[1] / "tests/fixtures/recall.xml").read_bytes()
    row, = cli.parse_feed(data)
    assert row["published"] == "2025-06-18" and "VÄRDEFULL" in row["title"]
    assert row["hazards"] == "Sample text 1232"
    assert row["categories"] == ["Kitchenware and containers"]
    url = cli.FEED + "?query=IKEA&sort_by=accc_published_date"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(data, "", url)):
        result = cli.run(["IKEA"])
        assert result["meta"]["feed_count"] == 1 and not result["meta"]["paging_complete"]
        assert result["results"] == [row]
    for bad in (b"", data[:-12], data.replace(b"item>", b"other>"),
                data.replace(b"The hazards", b"Unknown"), data.replace(b"2025-06", b"2024-06")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad, "", url)):
            assert cli.run(["IKEA"])["error"]["code"] == 6
    recent = cli.FEED + "?sort_by=accc_published_date"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(data.replace(b"2025", b"2005"), "", recent)):
        assert "stale" in cli.run([])["error"]["message"]
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="20"), 4),
                      (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.run([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "20"


def main():
    check_fixtures()
    print("[PASS] fixture: ACCC RSS, dates and failures")
    result = cli.run(["--limit", "1"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    row, = result["results"]
    assert row["published"] == result["meta"]["latest_data"] and row["hazards"]
    print("[PASS] live ACCC recalls", result["meta"]["feed_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
