#!/usr/bin/env python3
"""Check the RFS sample and one whole live snapshot."""
import contextlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/ratings.xml"
NOW = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)


def invoke(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["ratings", *args, "--json"])
    return code, json.loads(out.getvalue())


def fixture_checks():
    sample = SAMPLE.read_text(encoding="utf-8")
    with patch.object(cli.nzfetch, "fetch_text", return_value=sample), patch.object(cli, "datetime") as clock:
        clock.now.return_value = NOW
        code, data = invoke("--council", "sYdNey")
        assert code == 0 and data["meta"]["total_districts"] == 21
        row, = data["results"]
        assert row["district"] == "Greater Sydney Region"
        assert row["today"] == {"date": "2026-12-23", "rating": "HIGH", "total_fire_ban": "No"}
        assert row["tomorrow"]["date"] == "2026-12-24"
        assert invoke("--district", "Nowhere")[0] == 2
        assert invoke("--council", "")[0] == 2
    for bad in ("", "<rss/>", sample[:-14], sample.replace("REGIONNUMBER: 21", "REGIONNUMBER: 20"),
                sample.replace("FIREBANTOMORROW", "FLAG", 1), sample.replace("TODAY: No", "TODAY: ?", 1),
                sample.replace("22 Dec", "21 Dec"), sample.replace("22 Dec", "24 Dec"),
                sample.replace("<channel>", '<channel><link rel="next"/>')):
        try:
            cli.parse_feed(bad, NOW)
        except (ValueError, cli.ET.ParseError):
            continue
        raise AssertionError("Invalid snapshot accepted")
    for failure, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.RateLimited("429", retry_after="120"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=failure):
            code, data = invoke()
            assert code == expected and not data["results"]
            if isinstance(failure, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture districts, Sydney dates, bad input, schema and outage handling")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 21 and data["meta"]["paging_complete"]
        assert data["meta"]["latest_data"] and data["meta"]["retrieved_at"].endswith("Z")
        print("[PASS] live 21 districts", data["meta"]["latest_data"])
