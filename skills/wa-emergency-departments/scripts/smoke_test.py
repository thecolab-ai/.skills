#!/usr/bin/env python3
"""Check WA Health table parsing and one live snapshot."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/table.html").read_text()
    row = sample.split("<tbody>")[1].split("</tbody>")[0]
    page = sample.replace(row, "".join(row.replace("Example", f"Example {i}") for i in range(10)))
    now = datetime(2023, 12, 31, 16, 10, tzinfo=timezone.utc)
    stamp, rows = cli.parse(page, now)
    assert stamp == "2024-01-01T00:05+08:00" and len(rows) == 10
    assert rows[0]["hospital"] == "Example 0 Hospital" and rows[0]["triage_4_average_wait_minutes"] == 2
    for bad, clock in ((sample, now), ("", now), (page[:-10], now),
                       (page.replace("minutes", "seconds"), now),
                       (page.replace("T4 ave", "T3 ave"), now),
                       (page.replace("Example 1", "Example 0"), now),
                       (page.replace('waiting">2', 'waiting">8'), now),
                       (page, now + timedelta(hours=1)), (page, now - timedelta(days=1))):
        try:
            cli.parse(bad, clock)
        except ValueError:
            continue
        raise AssertionError("Invalid snapshot accepted")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.URL)), \
            patch.object(cli, "parse", return_value=(stamp, rows)):
        assert cli.run(["--hospital", "unknown"])["error"]["code"] == 2
        assert cli.run(["--hospital", "example 1"])["meta"]["returned"] == 1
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
    print("[PASS] fixture: ED table, counts, AWST, freshness and failures")
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert result["meta"]["latest_data"].endswith("+08:00")
    assert len(result["results"]) == 10
    print("[PASS] live hospital count", len(result["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
