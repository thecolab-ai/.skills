#!/usr/bin/env python3
"""Verify publication dates and meanings offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["xml"]


def invoke(code, response, *args, day="2026-12-24T05:30"):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(day).replace(tzinfo=cli.nztime.NZ)):
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = response.encode(), "application/rss+xml", cli.URL
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, SAMPLE)
    row, = data["results"]
    assert row["published_nz"] == "2026-12-24T00:00:00+13:00"
    assert row["kupu"] == "tākaro(hia)" and row["meaning"] == "play"
    assert data["meta"]["latest_data"] == "2026-12-24" and not data["meta"]["stale"]
    previous, = invoke(0, SAMPLE, "--date", "2026-12-23")["results"]
    assert previous["lesson_url"].endswith("=518")
    stale = invoke(0, SAMPLE, "--recent", day="2026-12-25")
    assert stale["meta"]["stale"] and stale["meta"]["returned"] == 2
    invoke(6, SAMPLE, day="2026-12-25")
    winter = SAMPLE.replace("Wed, 23 Dec", "Tue, 23 Jun").replace("Tue, 22 Dec", "Mon, 22 Jun")
    winter = winter.replace("11:00:00", "12:00:00")
    row, = invoke(0, winter, day="2026-06-24T03:00")["results"]
    assert row["published_nz"] == "2026-06-24T00:00:00+12:00"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    for invalid in ("2026-02-29", "yesterday", "2026-12-10", "2026-12-26"):
        invoke(2, SAMPLE, "--date", invalid)
    invoke(2, SAMPLE, "--page", "2")
    invoke(6, SAMPLE, day="2026-12-20")
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("22 Dec", "20 Dec"), SAMPLE.replace("22 Dec", "23 Dec"),
                SAMPLE.replace(": play", ": "), SAMPLE.replace("ShowKupu", "Other"),
                SAMPLE.replace("</channel>", '<link rel="next"/></channel>'),
                SAMPLE.replace("<item>", "<other>").replace("</item>", "</other>")):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] NZ dates, meanings, stale and incomplete feeds, source failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
