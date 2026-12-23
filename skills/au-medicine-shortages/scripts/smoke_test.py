#!/usr/bin/env python3
"""Check export parsing, cross-checks and a live query."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    data = (Path(__file__).resolve().parents[1] / "tests/fixtures/report.csv").read_bytes()
    page = "<html><p>AUST R: 123</p><p>AUST R: 1234</p></html>"
    now = datetime(2025, 4, 1, 10, tzinfo=timezone.utc)
    stamp, rows = cli.parse(data, page, now)
    assert stamp == "2025-04-01T21:00:00" and len(rows) == 2
    assert rows[0]["impact_end"] == "2025-04-30" and rows[1]["impact_end"] is None
    assert rows[1]["deletion_from_market"] == "2025-05-31"
    for bad in (b"", data[:-1], data.replace(b"1234", b"123"),
                data.replace(b"ARTG ID", b"number"), data.replace(b"1 April", b"1 March"),
                data.replace(b"Current", b"New"), data.split(b'"1234"')[0]):
        try:
            cli.parse(bad, page, now)
        except ValueError:
            continue
        raise AssertionError("Invalid export accepted")
    with patch.object(cli, "fetch", return_value=b""), patch.object(cli, "parse", return_value=(stamp, rows)):
        assert cli.run(["123"])["results"] == rows[:1]
        assert cli.run(["EXAMPLE", "--status", "discontinued"])["results"] == rows[1:]
        assert cli.run(["unknown"])["meta"]["warning"]
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="20"), 4),
                      (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.run(["example"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "20"


def main():
    check_fixtures()
    print("[PASS] fixture: active export, report matching and errors")
    result = cli.run(["a"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert result["meta"]["total_reports"] >= len(result["results"]) > 0
    assert all(r["artg_id"] and r["last_updated"] for r in result["results"])
    print("[PASS] live TGA report ID sets match", result["meta"]["total_reports"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
