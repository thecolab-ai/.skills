#!/usr/bin/env python3
"""Verify council document links and one public listing."""
import io
from datetime import datetime
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].endswith(".infocouncil.biz/")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).parents[1] / "tests/fixtures/list.html").read_text()
    query = ("--council", "orange")
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        for args in ((), ("--council", "other"), (*query, "--month", "2026-13"), (*query, "--month", "2025-01"),
                     (*query, "--meeting", "")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = sample.encode(), "text/html", cli.URL
        code, result = run(*query, "--month", "2026-12", "--meeting", "OUN")
        assert code == 0 and result["meta"]["latest_data"] == "2026-12-15"
        first, second = result["results"]
        assert first["minutes"] == [] and first["local_time_text"] == "6:00 PM"
        assert second["date"] == "2026-12-01" and second["minutes"][0]["url"].endswith("16049.PDF")
        assert run(*query, "--meeting", "nonexistent")[0] == run(*query, "--month", "2026-09")[0] == 2
        clock.now.return_value = datetime(2027, 1, 1)
        code, result = run(*query)
        assert code == 0 and result["meta"]["listing_year"] == 2026
        assert result["results"][0]["date"] == "2026-12-15"
        assert run(*query, "--month", "2026-12")[0] == 0
        code, result = run(*query, "--month", "2027-01")
        assert code == 2 and "2026" in result["error"]["message"]
        clock.now.return_value = datetime(2027, 3, 15)  # exactly 90 days
        assert run(*query)[0] == 0
        clock.now.return_value = datetime(2027, 3, 16)
        assert "90 days" in run(*query)[1]["meta"]["warning"]
        clock.now.return_value = datetime(2026, 12, 23)
        for bad in ("", sample[:-12], sample.replace("bpsGridAgenda", "bpsGridFiles"),
                    sample.replace("RedirectToDoc.aspx", "https://example.org"),
                    sample.replace('value="2026"', 'value="2025"'),
                    sample.replace("2026", "2027"),
                    sample.replace("bpsGridMenuAltItem", "bpsGridPager")):
            fetch.return_value = bad.encode(), "text/html", cli.URL
            assert run(*query)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture meeting links, local times, filters and failures")
    code, result = run("--council", "orange")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and any(r["agenda"] for r in result["results"])
    print("[PASS] live Orange meeting list")


if __name__ == "__main__":
    main()
